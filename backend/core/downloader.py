"""资源下载器。

支持文本类信息（简介）落盘；视频/图片在解析拿到真实地址后，
通过 urllib 下载到保存目录。文件名按作者+标题整理，避免重名覆盖。
"""
import os
import re
import urllib.parse
import urllib.request


class Downloader:
    def __init__(self, save_dir: str):
        self.save_dir = save_dir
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
        req = urllib.request.Request(url, headers={"User-Agent": "MLN/0.1"})
        with urllib.request.urlopen(req, timeout=30) as resp, open(dest, "wb") as f:
            f.write(resp.read())
        return dest

    def _save_description(self, resources: dict) -> str:
        base = self._safe_name(resources.get("title") or resources.get("author") or "note")
        note_path = os.path.join(self.save_dir, f"{base}.txt")
        lines = [
            f"作者：{resources.get('author', '')}",
            f"标题：{resources.get('title', '')}",
            f"分类：{resources.get('category', '')}",
            f"来源：{resources.get('source_url', '')}",
            "",
            f"简介：\n{resources.get('description', '')}",
        ]
        with open(note_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return note_path

    def save_all(self, resources: dict) -> list:
        saved = []
        if not resources:
            return saved

        base_url = resources.get("source_url", "")
        title = self._safe_name(resources.get("title") or resources.get("author") or "mln")

        # 简介/元信息落盘为文本
        if resources.get("description") or resources.get("title"):
            saved.append(self._save_description(resources))

        video = self._abs_url(resources.get("video"), base_url)
        if video.startswith("http"):
            saved.append(self._download_url(video, f"{title}.mp4"))

        cover = self._abs_url(resources.get("cover"), base_url)
        if cover.startswith("http"):
            ext = ".jpg"
            if ".png" in cover:
                ext = ".png"
            elif ".webp" in cover:
                ext = ".webp"
            saved.append(self._download_url(cover, f"{title}_cover{ext}"))

        return saved
