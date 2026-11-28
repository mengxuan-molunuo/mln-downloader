"""真实视频流解析与下载（基于 yt-dlp）。

前端在内置浏览器里抓到的通常是 ``blob:`` 分片流地址，无法在系统网络层直链下载。
本模块改为按“视频页面链接”交给 yt-dlp，提取真实音视频分片，再用 ffmpeg 合流成 MP4 落盘。

设计要点：
- 只处理公开可访问、用户有权保存的内容；不提供去水印、批量搬运等功能。
- 优先使用随包携带的后端虚拟环境解释器与 ffmpeg，避免依赖用户系统环境。
- 支持传入登录态 Cookie 文件（由主进程从内置浏览器会话导出），
  抖音 / 快手 / 小红书 / TikTok 等需要登录的设备会因此可用。
- 失败原因会原样回传，前端能看到到底是“需要登录”“需要代理”还是地址无效。
"""
import os
import shutil
import winreg

try:
    import yt_dlp  # type: ignore
    _HAS_YTDLP = True
    try:
        from yt_dlp.version import __version__ as _YTDLP_VERSION
    except Exception:
        _YTDLP_VERSION = ""
except Exception:  # pragma: no cover - 环境未安装时降级
    _HAS_YTDLP = False
    _YTDLP_VERSION = ""


def version() -> str:
    return _YTDLP_VERSION


def _system_proxy() -> str:
    """读取 Windows 系统代理（IE/注册表），返回 http://127.0.0.1:port 形式；无则空串。"""
    for env in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY"):
        if os.environ.get(env):
            return os.environ[env]
    if os.name != "nt":
        return ""
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
        )
        enable, _ = winreg.QueryValueEx(key, "ProxyEnable")
        server, _ = winreg.QueryValueEx(key, "ProxyServer")
        winreg.CloseKey(key)
        if enable and server:
            if "=" in server and ";" in server:
                for part in server.split(";"):
                    if part.lower().startswith("https="):
                        return "http://" + part.split("=", 1)[1]
            return "http://" + server
    except Exception:
        pass
    return ""


def _ffmpeg_dir() -> str:
    """定位 ffmpeg 所在目录：随包 backend/bin > 系统 PATH。"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for c in (os.path.join(here, "bin"), os.path.join(here, "..", "bin")):
        if os.path.isdir(c) and (
            os.path.isfile(os.path.join(c, "ffmpeg.exe")) or shutil.which("ffmpeg", path=c)
        ):
            return os.path.abspath(c)
    sys_ff = shutil.which("ffmpeg")
    return os.path.dirname(sys_ff) if sys_ff else ""


def ffmpeg_ready() -> bool:
    return bool(_ffmpeg_dir())


def _common_opts(save_dir: str, cookies_file: str = "", proxy: str = "") -> dict:
    opts = {
        "outtmpl": os.path.join(save_dir, "%(title).80B [%(id)s].%(ext)s"),
        "format": "bestvideo[vcodec^=avc1]+bestaudio[ext=m4a]/bestvideo[vcodec^=avc1]+bestaudio/bestvideo+bestaudio/best",
        "format_sort": ["vcodec:h264", "res:1080", "ext:mp4"],
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "retries": 3,
        "fragment_retries": 3,
        "extractor_retries": 2,
        "socket_timeout": 30,
        "ignoreerrors": False,
        "windowsfilenames": True,
    }
    ffdir = _ffmpeg_dir()
    if ffdir:
        opts["ffmpeg_location"] = ffdir
    proxy = proxy or _system_proxy()
    if proxy:
        opts["proxy"] = proxy
    if cookies_file and os.path.isfile(cookies_file):
        opts["cookiefile"] = cookies_file
    return opts


def available() -> bool:
    return _HAS_YTDLP


def probe(url: str, cookies_file: str = "", proxy: str = "") -> dict:
    """只解析元信息，不下载。返回标题/作者/封面/时长，以及失败原因。"""
    info: dict = {
        "title": "", "author": "", "cover": "", "duration": "",
        "source_url": url, "extractable": False, "error": "",
    }
    if not _HAS_YTDLP:
        info["error"] = "yt-dlp 不可用"
        return info
    if not url:
        info["error"] = "缺少页面链接"
        return info
    opts = _common_opts(os.getcwd(), cookies_file, proxy)
    opts["skip_download"] = True
    # 网络抖动常见（B站元信息接口偶发超时），重试两次再判失败
    for attempt in range(3):
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                meta = ydl.extract_info(url, download=False)
            if meta.get("_type") == "playlist" and meta.get("entries"):
                entries = [e for e in meta["entries"] if e]
                if entries:
                    meta = entries[0]
            info["title"] = (meta.get("title") or "").strip()
            info["author"] = (meta.get("uploader") or meta.get("creator")
                              or meta.get("channel") or "").strip()
            info["cover"] = meta.get("thumbnail") or ""
            info["duration"] = meta.get("duration") or ""
            info["source_url"] = meta.get("webpage_url") or url
            info["extractable"] = True
            info["error"] = ""
            break
        except Exception as exc:
            info["error"] = _friendly_error(exc)
    return info


def download(url: str, save_dir: str, title_hint: str = "",
             cookies_file: str = "", proxy: str = "") -> dict:
    """下载视频并合流为 MP4。返回 {"ok","video","message","error"}。"""
    result = {"ok": False, "video": "", "message": "", "error": ""}
    if not _HAS_YTDLP:
        result["message"] = "yt-dlp 不可用，无法解析视频流"
        return result
    if not url:
        result["message"] = "缺少视频页面链接"
        return result

    os.makedirs(save_dir, exist_ok=True)
    opts = _common_opts(save_dir, cookies_file, proxy)
    if title_hint:
        safe = "".join(c for c in title_hint if c not in '\\/:*?"<>|').strip()
        if safe:
            opts["outtmpl"] = os.path.join(save_dir, f"{safe}.%(ext)s")

    before = set(os.listdir(save_dir))
    for attempt in range(2):
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
            after = set(os.listdir(save_dir))
            new_files = [f for f in (after - before) if f.lower().endswith(".mp4")]
            if new_files:
                result["ok"] = True
                result["video"] = os.path.join(save_dir, sorted(new_files)[0])
                result["message"] = "视频下载完成"
            else:
                result["message"] = "下载结束但未生成 MP4（可能只有音频或合流失败）"
            break
        except Exception as exc:
            result["error"] = _friendly_error(exc)
            result["message"] = "视频下载失败"
    return result


def _friendly_error(exc: Exception) -> str:
    """把 yt-dlp 异常转成可读中文提示，并保留原始信息便于排查。"""
    raw = str(exc).strip()
    low = raw.lower()
    if "sign in" in low or "login" in low or "cookie" in low or "account" in low:
        hint = "该平台内容需要登录：请在内置浏览器里登录后再试"
    elif "proxy" in low or "timed out" in low or "connection" in low \
            or "ssl" in low or "getaddrinfo" in low or "resolve" in low:
        hint = "网络连接失败：该平台可能需要代理，请在系统代理开启后重试"
    elif "unsupported url" in low:
        hint = "该链接不是可解析的视频页面"
    elif "private" in low or "not available" in low:
        hint = "内容不可访问（可能是私密/已删除/地区限制）"
    elif "ffmpeg" in low or "merg" in low:
        hint = "合流失败：请检查 ffmpeg 是否可用"
    else:
        hint = "解析失败"
    return f"{hint}｜{raw}" if raw else hint
