"""资源下载器。

分两类处理：
- 视频：按“视频页面链接”交给 yt-dlp 提取真实分片并合流成 MP4；
  浏览器抓到的 ``blob:`` 分片流地址不可直链下载，一律跳过。
- 静态资源（封面、头像、简介文本）：地址可直链时直接落盘。
"""
import os
import re
import urllib.parse
import urllib.request

from core import video_extractor


class Downloader:
    def __init__(self, save_dir: str):
        self.save_dir = save_dir
        self.last_video_result = {}
        os.makedirs(save_dir, exist_ok=True)

    @staticmethod
    def _safe_name(name: str) -> str:
        name = re.sub(r'[\\/:*?"<>|]', "_", name or "mln")
        return name.strip() or "mln"

    @staticmethod
    def _abs_url(url: str, base: str = "") -> str:
        if not url:
            return ""
        if url.startswith("http"):
            return url
        if base:
            return urllib.parse.urljoin(base, url)
        return url

    def _download_url(self, url: str, filename: str) -> str:
        dest = os.path.join(self.save_dir, filename)
        req = urllib.request.Request(url, headers={"User-Agent": "MLN/0.2"})
        with urllib.request.urlopen(req, timeout=30) as resp, open(dest, "wb") as f:
            shutil_copy(resp, f)
        return dest

    def _save_description(self, resources: dict) -> str:
        base = self._safe_name(resources.get("title") or resources.get("author") or "note")
        note_path = os.path.join(self.save_dir, f"{base}.txt")
        lines = [
            f"作者：{resources.get('author', '')}",
            f"标题：{resources.get('title', '')}",
            f"分类：{resources.get('category', '')}",
            f"来源：{resources.get('source_url', '')}",
            f"时长：{resources.get('duration', '')}",
            "",
            f"简介：\n{resources.get('description', '')}",
        ]
        with open(note_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return note_path

    def _download_video(self, resources: dict, title: str,
                        cookies_file: str = "", proxy: str = "") -> str:
        """优先按页面链接用 yt-dlp 下载 MP4；返回落盘路径，失败返回空串。"""
        page_url = resources.get("source_url") or ""
        if not page_url or not page_url.startswith("http"):
            self.last_video_result = {"ok": False, "error": "缺少页面链接"}
            return ""
        if not video_extractor.available():
            self.last_video_result = {"ok": False, "error": "yt-dlp 不可用"}
            return ""

        result = video_extractor.download(
            page_url, self.save_dir, title_hint=title,
            cookies_file=cookies_file, proxy=proxy
        )
        self.last_video_result = result
        return result.get("video", "") if result.get("ok") else ""

    def save_all(self, resources: dict, cookies_file: str = "", proxy: str = "") -> list:
        saved = []
        self.last_video_result = {}
        if not resources:
            return saved

        title = self._safe_name(resources.get("title") or resources.get("author") or "mln")

        # 简介/元信息落盘为文本
        if resources.get("description") or resources.get("title"):
            saved.append(self._save_description(resources))

        # 视频：yt-dlp 按页面链接提取真实分片并合流 MP4
        video_path = self._download_video(resources, title, cookies_file, proxy)
        if video_path:
            saved.append(video_path)

        # 封面：可直链的静态图片直接下载
        base_url = resources.get("source_url", "")
        cover = self._abs_url(resources.get("cover"), base_url)
        if cover.startswith("http"):
            ext = ".jpg"
            if ".png" in cover:
                ext = ".png"
            elif ".webp" in cover:
                ext = ".webp"
            try:
                saved.append(self._download_url(cover, f"{title}_cover{ext}"))
            except Exception:
                # 封面失败不阻断整体流程
                pass

        return saved


def shutil_copy(src, dst):
    """流式拷贝，避免大文件一次性读进内存。"""
    while True:
        chunk = src.read(1024 * 1024)
        if not chunk:
            break
        dst.write(chunk)
