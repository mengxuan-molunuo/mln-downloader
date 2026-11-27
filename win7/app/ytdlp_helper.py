# -*- coding: utf-8 -*-
"""多平台解析与下载（yt-dlp 兜底）。

B站优先走官方 API；YouTube / 抖音 / 小红书 / 快手 / TikTok 等链接交给 yt-dlp。
Python 3.8 兼容。
"""
import os
import tempfile

try:
    import yt_dlp
    HAS_YTDLP = True
except Exception:
    HAS_YTDLP = False


class YtDlpHelper:
    def __init__(self, proxies=None):
        self.cookie_str = None
        self.cookiefile = None
        self.proxies = proxies or None

    def available(self):
        return HAS_YTDLP

    def _proxy_opts(self):
        if not self.proxies:
            return {}
        proxy = self.proxies.get("https") or self.proxies.get("http")
        return {"proxy": proxy} if proxy else {}

    def _ensure_cookie_file(self):
        if not self.cookie_str:
            return None
        if self.cookiefile and os.path.exists(self.cookiefile):
            return self.cookiefile
        fd, path = tempfile.mkstemp(suffix=".txt", prefix="cookies_")
        os.close(fd)
        with open(path, "w", encoding="utf-8") as f:
            f.write("# Netscape HTTP Cookie File\n")
            for pair in self.cookie_str.split(";"):
                pair = pair.strip()
                if "=" in pair:
                    k, v = pair.split("=", 1)
                    f.write(".bilibili.com\tTRUE\t/\tFALSE\t9999999999\t%s\t%s\n" % (k.strip(), v.strip()))
        self.cookiefile = path
        return path

    def fetch_formats(self, url):
        if not HAS_YTDLP:
            return {"ok": False, "error": "yt-dlp 未安装"}
        opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True}
        opts.update(self._proxy_opts())
        cf = self._ensure_cookie_file()
        if cf:
            opts["cookiefile"] = cf
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as e:
            return {"ok": False, "error": str(e)}
        if info.get("_type") == "playlist" and info.get("entries"):
            entries = [e for e in info["entries"] if e]
            if entries:
                info = entries[0]
        vfmts = []
        for f in info.get("formats", []):
            if f.get("vcodec") and f["vcodec"] != "none" and f.get("height"):
                vfmts.append({"format_id": f.get("format_id"), "height": f.get("height"),
                              "ext": f.get("ext", "mp4"),
                              "filesize": f.get("filesize") or f.get("filesize_approx")})
        seen = {}
        for v in vfmts:
            h = v["height"]
            if h not in seen or (v["filesize"] or 0) > (seen[h]["filesize"] or 0):
                seen[h] = v
        vfmts = sorted(seen.values(), key=lambda x: -x["height"])
        return {
            "ok": True, "title": info.get("title", "未知标题"),
            "uploader": info.get("uploader") or info.get("channel") or "未知",
            "duration": info.get("duration"), "thumbnail": info.get("thumbnail"),
            "view_count": info.get("view_count"), "formats": vfmts, "raw_url": url,
        }

    def download(self, url, dest_dir, quality="best", want_thumbnail=False,
                 want_subs=False, progress_cb=None, cancel_check=None):
        opts = {
            "outtmpl": os.path.join(dest_dir, "%(title)s.%(ext)s"),
            "quiet": True, "no_warnings": True,
            "progress_hooks": [lambda d: self._hook(d, progress_cb, cancel_check)],
        }
        opts.update(self._proxy_opts())
        cf = self._ensure_cookie_file()
        if cf:
            opts["cookiefile"] = cf
        if want_thumbnail:
            opts["writethumbnail"] = True
        if want_subs:
            opts["writesubtitles"] = True
            opts["writeautomaticsub"] = True
            opts["subtitleslangs"] = ["zh", "zh-CN", "en"]
        qmap = {"best": "bestvideo+bestaudio/best",
                "1080p": "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
                "720p": "bestvideo[height<=720]+bestaudio/best[height<=720]/best",
                "480p": "bestvideo[height<=480]+bestaudio/best[height<=480]/best",
                "audio": "bestaudio/best"}
        if quality == "audio":
            opts["format"] = qmap["audio"]
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}]
        else:
            opts["format"] = qmap.get(quality, qmap["best"])
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
            return True, "下载完成"
        except Exception as e:
            return False, str(e)

    @staticmethod
    def _hook(d, cb, cancel_check):
        if cancel_check and cancel_check():
            raise yt_dlp.utils.DownloadCancelled("用户取消")
        if cb and d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes", 0)
            pct = (downloaded / total * 100) if total else 0
            cb(pct)
