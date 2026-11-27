"""真实视频流解析与下载（基于 yt-dlp）。

前端在内置浏览器里抓到的通常是 ``blob:`` 分片流地址，无法在系统网络层直链下载。
本模块改为按“视频页面链接”交给 yt-dlp，提取真实音视频分片，再用 ffmpeg 合流成 MP4 落盘。

设计要点：
- 只处理公开可访问、用户有权保存的内容；不提供去水印、批量搬运等功能。
- 优先使用随包携带的后端虚拟环境解释器与 ffmpeg，避免依赖用户系统环境。
- yt-dlp 为可选增强：若未安装或提取失败，返回空信息，由上层回退到静态资源下载。
"""
import json
import os
import shutil
import winreg

try:
    import yt_dlp  # type: ignore
    _HAS_YTDLP = True
except Exception:  # pragma: no cover - 环境未安装时降级
    _HAS_YTDLP = False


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
            # 可能形如 "127.0.0.1:7890" 或 "http=...;https=..."
            if "=" in server and ";" in server:
                for part in server.split(";"):
                    if part.lower().startswith("https="):
                        return "http://" + part.split("=", 1)[1]
            return "http://" + server
    except Exception:
        pass
    return ""


def _ffmpeg_dir() -> str:
    """定位 ffmpeg 所在目录：随包 resources/bin > 系统 PATH。"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [
        os.path.join(here, "bin"),            # backend/bin（开发态）
        os.path.join(here, "..", "bin"),      # resources/bin（打包态兜底）
    ]
    for c in candidates:
        if c and os.path.isdir(c):
            if os.path.isfile(os.path.join(c, "ffmpeg.exe")) or \
               shutil.which("ffmpeg", path=c):
                return os.path.abspath(c)
    sys_ff = shutil.which("ffmpeg")
    return os.path.dirname(sys_ff) if sys_ff else ""


def _common_opts(save_dir: str) -> dict:
    opts = {
        "outtmpl": os.path.join(save_dir, "%(title).80B [%(id)s].%(ext)s"),
        "format": "bestvideo+bestaudio/best",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "retries": 3,
        "fragment_retries": 3,
        "ignoreerrors": False,
    }
    ffdir = _ffmpeg_dir()
    if ffdir:
        opts["ffmpeg_location"] = ffdir
    proxy = _system_proxy()
    if proxy:
        opts["proxy"] = proxy
    return opts


def available() -> bool:
    """yt-dlp 是否可用。"""
    return _HAS_YTDLP


def probe(url: str) -> dict:
    """只解析元信息，不下载。返回标题/作者/封面/时长/来源链接。"""
    info: dict = {
        "title": "", "author": "", "cover": "", "duration": "",
        "source_url": url, "extractable": False
    }
    if not _HAS_YTDLP or not url:
        return info
    opts = _common_opts(os.getcwd())
    opts["skip_download"] = True
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            meta = ydl.extract_info(url, download=False)
        info["title"] = (meta.get("title") or "").strip()
        info["author"] = (meta.get("uploader") or meta.get("creator") or
                          meta.get("channel") or "").strip()
        info["cover"] = meta.get("thumbnail") or ""
        info["duration"] = meta.get("duration") or ""
        info["source_url"] = meta.get("webpage_url") or url
        info["extractable"] = True
    except Exception:
        # 提取失败保持空信息，上层按静态资源处理
        pass
    return info


def download(url: str, save_dir: str, title_hint: str = "") -> dict:
    """下载视频并合流为 MP4。

    返回 {"ok": bool, "video": 落盘路径或 "", "message": str}。
    """
    result = {"ok": False, "video": "", "message": ""}
    if not _HAS_YTDLP:
        result["message"] = "yt-dlp 未安装，无法解析视频流"
        return result
    if not url:
        result["message"] = "缺少视频页面链接"
        return result

    os.makedirs(save_dir, exist_ok=True)
    opts = _common_opts(save_dir)
    if title_hint:
        safe = "".join(c for c in title_hint if c not in '\\/:*?"<>|').strip()
        if safe:
            opts["outtmpl"] = os.path.join(save_dir, f"{safe}.%(ext)s")

    before = set(os.listdir(save_dir))
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
        after = set(os.listdir(save_dir))
        new_files = [f for f in (after - before) if f.lower().endswith(".mp4")]
        if new_files:
            result["ok"] = True
            result["video"] = os.path.join(save_dir, sorted(new_files)[0])
        else:
            result["message"] = "下载完成但未生成 MP4（可能仅有音频或合流失败）"
    except Exception as exc:
        result["message"] = f"视频下载失败：{exc}"
    return result
