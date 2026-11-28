# -*- coding: utf-8 -*-
"""多平台解析与下载（yt-dlp 兜底）。Python 3.8 兼容。

与 Electron 版不同，Win7 版没有内嵌浏览器会话，所以 Cookie 由用户按平台
粘贴保存（Netscape 格式文件），解析/下载时按目标 URL 的域名自动挑选对应
的 cookie 文件。旧版本把 cookie 域硬编码成 .bilibili.com，导致其它平台
的登录态永远无效，这里改掉。
"""
import os
import tempfile

try:
    import yt_dlp
    HAS_YTDLP = True
except Exception:  # pragma: no cover
    HAS_YTDLP = False

# 平台 -> 该平台 cookie 应归属的域名（Netscape 文件第一列）
PLATFORM_DOMAINS = {
    "bilibili": [".bilibili.com"],
    "douyin": [".douyin.com", ".iesdouyin.com"],
    "kuaishou": [".kuaishou.com"],
    "xiaohongshu": [".xiaohongshu.com"],
    "tiktok": [".tiktok.com"],
    "twitch": [".twitch.tv"],
    "reddit": [".reddit.com"],
    "twitter": [".x.com", ".twitter.com"],
    "youtube": [".youtube.com"],
    "instagram": [".instagram.com"],
}

_ERROR_HINTS = [
    ("Fresh cookies", "需要登录 Cookie：请在「平台 Cookie」里粘贴该平台的 Cookie 后重试"),
    ("login required", "需要登录 Cookie：请在「平台 Cookie」里粘贴该平台的 Cookie 后重试"),
    ("Sign in to confirm", "需要登录 Cookie：请粘贴该平台 Cookie 后重试"),
    ("a_bogus", "抖音签名风控（a_bogus）拦截了 yt-dlp 的详情接口，当前版本暂无法解析"),
    ("Unsupported URL", "该链接暂不受支持，请换分享短链或视频详情页链接"),
    ("is not a valid URL", "链接格式不对，请粘贴完整视频地址"),
    ("Private video", "视频为私密/仅好友可见，无法下载"),
    ("members-only", "会员专享内容，需要对应平台的会员 Cookie"),
    ("not available in your country", "地区限制，需要对应地区的代理"),
    ("timed out", "网络连接超时，请检查网络或开启代理后重试"),
    ("handshake", "TLS 握手超时，该平台可能需要代理"),
    ("Unable to download webpage", "打不开页面，请检查网络或开启代理后重试"),
    ("HTTP Error 403", "被平台拒绝（403），通常需要 Cookie 或代理"),
    ("HTTP Error 404", "视频不存在或已删除"),
    ("certificate", "证书校验失败，请检查系统代理设置"),
    ("No video formats found", "未找到可下载的视频流（可能需登录或为图文内容）"),
]


def friendly_error(exc):
    """把 yt-dlp 英文异常转成中文提示。"""
    text = str(exc or "")
    low = text.lower()
    for key, hint in _ERROR_HINTS:
        if key.lower() in low:
            return "%s｜%s" % (hint, text[:160])
    return text[:200] or "未知错误"


class YtDlpHelper(object):
    def __init__(self, proxies=None, cookie_dir=None):
        self.proxies = proxies or None
        self.cookie_dir = cookie_dir
        self.cookiefile = None  # 兼容旧属性引用
        if cookie_dir:
            try:
                os.makedirs(cookie_dir, exist_ok=True)
            except Exception:
                pass

    # ---------- 基础 ----------
    def available(self):
        return HAS_YTDLP

    def version(self):
        try:
            return yt_dlp.version.__version__
        except Exception:
            return ""

    def _proxy_opts(self):
        if not self.proxies:
            return {}
        proxy = self.proxies.get("https") or self.proxies.get("http")
        return {"proxy": proxy} if proxy else {}

    # ---------- Cookie 管理 ----------
    def cookie_path(self, platform):
        if not self.cookie_dir:
            return None
        return os.path.join(self.cookie_dir, "%s.txt" % platform)

    def save_platform_cookies(self, platform, cookie_str):
        """保存某平台 Cookie。支持裸 Cookie 串（k=v; k=v）或完整 Netscape 文本。"""
        platform = (platform or "").strip().lower()
        if platform not in PLATFORM_DOMAINS:
            return False, "不支持的平台：%s" % platform
        if not cookie_str or not cookie_str.strip():
            return False, "Cookie 内容为空"
        path = self.cookie_path(platform)
        if not path:
            return False, "Cookie 目录不可用"
        text = cookie_str.strip()
        try:
            if text.startswith("# Netscape") or "\t" in text:
                # 已是 Netscape 格式，原样保存但确保首行注释
                body = text if text.startswith("# Netscape") else "# Netscape HTTP Cookie File\n" + text
            else:
                domain = PLATFORM_DOMAINS[platform][0]
                lines = ["# Netscape HTTP Cookie File"]
                for pair in text.replace("\n", ";").split(";"):
                    pair = pair.strip()
                    if "=" not in pair:
                        continue
                    k, v = pair.split("=", 1)
                    k, v = k.strip(), v.strip()
                    if not k:
                        continue
                    lines.append("%s\tTRUE\t/\tFALSE\t9999999999\t%s\t%s" % (domain, k, v))
                body = "\n".join(lines)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(body + "\n")
            return True, "已保存到 %s" % os.path.basename(path)
        except Exception as e:
            return False, "保存失败：%s" % e

    def clear_platform_cookies(self, platform):
        path = self.cookie_path((platform or "").lower())
        if path and os.path.exists(path):
            try:
                os.remove(path)
                return True
            except Exception:
                return False
        return False

    def platform_cookie_status(self):
        status = {}
        for p in PLATFORM_DOMAINS:
            path = self.cookie_path(p)
            status[p] = bool(path and os.path.exists(path))
        return status

    def _cookiefile_for(self, url):
        """按 URL 域名挑选最匹配的 cookie 文件。"""
        if not self.cookie_dir:
            return None
        try:
            from urllib.parse import urlparse
            host = (urlparse(url or "").hostname or "").lower()
        except Exception:
            host = ""
        if not host:
            return None
        best, best_len = None, -1
        for platform, domains in PLATFORM_DOMAINS.items():
            path = self.cookie_path(platform)
            if not path or not os.path.exists(path):
                continue
            for d in domains:
                d_clean = d.lstrip(".")
                if host == d_clean or host.endswith("." + d_clean):
                    if len(d_clean) > best_len:
                        best, best_len = path, len(d_clean)
        return best

    # ---------- yt-dlp 公共参数 ----------
    def _base_opts(self, url):
        opts = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "socket_timeout": 30,
            "extractor_retries": 2,
            "retries": 3,
            "fragment_retries": 3,
            "windowsfilenames": True,   # Win7 路径更保守
            "restrictfilenames": False,
        }
        opts.update(self._proxy_opts())
        cf = self._cookiefile_for(url)
        if cf:
            opts["cookiefile"] = cf
        return opts

    # ---------- 解析 ----------
    def fetch_formats(self, url):
        if not HAS_YTDLP:
            return {"ok": False, "error": "yt-dlp 未安装"}
        opts = self._base_opts(url)
        opts["skip_download"] = True
        error = ""
        info = None
        for attempt in range(2):
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                error = ""
                break
            except Exception as e:
                error = friendly_error(e)
                info = None
        if not info:
            return {"ok": False, "error": error or "解析失败"}
        if info.get("_type") == "playlist" and info.get("entries"):
            entries = [e for e in info["entries"] if e]
            if entries:
                info = entries[0]
        vfmts = []
        for f in info.get("formats", []):
            if f.get("vcodec") and f["vcodec"] != "none" and f.get("height"):
                vfmts.append({
                    "format_id": f.get("format_id"),
                    "height": f.get("height"),
                    "ext": f.get("ext", "mp4"),
                    "vcodec": (f.get("vcodec") or "")[:10],
                    "filesize": f.get("filesize") or f.get("filesize_approx"),
                })
        seen = {}
        for v in vfmts:
            h = v["height"]
            if h not in seen or (v["filesize"] or 0) > (seen[h]["filesize"] or 0):
                seen[h] = v
        vfmts = sorted(seen.values(), key=lambda x: -x["height"])
        return {
            "ok": True,
            "title": info.get("title") or "未知标题",
            "uploader": info.get("uploader") or info.get("channel") or "未知",
            "duration": info.get("duration"),
            "thumbnail": info.get("thumbnail"),
            "desc": (info.get("description") or "")[:500],
            "view_count": info.get("view_count"),
            "formats": vfmts,
            "raw_url": info.get("webpage_url") or url,
            "cookie_used": bool(self._cookiefile_for(url)),
        }

    # ---------- 下载 ----------
    def download(self, url, dest_dir, quality="best", want_thumbnail=False,
                 want_subs=False, progress_cb=None, cancel_check=None):
        opts = self._base_opts(url)
        opts.update({
            "outtmpl": os.path.join(dest_dir, "%(title)s.%(ext)s"),
            "progress_hooks": [lambda d: self._hook(d, progress_cb, cancel_check)],
        })
        if want_thumbnail:
            opts["writethumbnail"] = True
        if want_subs:
            opts["writesubtitles"] = True
            opts["writeautomaticsub"] = True
            opts["subtitleslangs"] = ["zh", "zh-CN", "en"]
        # H.264 优先：老播放器/剪辑软件兼容性最好
        qmap = {
            "best": "bv*[vcodec^=avc1]+ba[acodec^=mp4a]/bv*[vcodec^=avc1]+ba/bv*+ba/b",
            "1080p": "bv*[height<=1080][vcodec^=avc1]+ba[acodec^=mp4a]/bv*[height<=1080]+ba/b[height<=1080]/b",
            "720p": "bv*[height<=720][vcodec^=avc1]+ba[acodec^=mp4a]/bv*[height<=720]+ba/b[height<=720]/b",
            "480p": "bv*[height<=480][vcodec^=avc1]+ba[acodec^=mp4a]/bv*[height<=480]+ba/b[height<=480]/b",
            "360p": "bv*[height<=360]+ba/b[height<=360]/b",
            "audio": "bestaudio/best",
        }
        if quality == "audio":
            opts["format"] = qmap["audio"]
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}]
        else:
            opts["format"] = qmap.get(quality, qmap["best"])
        last_err = ""
        for attempt in range(2):
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([url])
                return True, "下载完成"
            except Exception as e:
                last_err = friendly_error(e)
                if cancel_check and cancel_check():
                    return False, "已取消"
                if "取消" in str(e):
                    return False, "已取消"
        return False, last_err or "下载失败"

    @staticmethod
    def _hook(d, cb, cancel_check):
        if cancel_check and cancel_check():
            raise yt_dlp.utils.DownloadCancelled("用户取消")
        if cb and d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes", 0)
            pct = (downloaded / total * 100) if total else 0
            cb(pct)
