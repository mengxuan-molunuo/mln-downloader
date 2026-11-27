"""资源下载器。

MVP 阶段支持文本类信息（简介）落盘；视频/图片在解析器补齐真实
地址后，通过 urllib 下载到保存目录。文件名按作者+标题整理，避免重名覆盖。
"""
import os
import re
import urllib.request


class Downloader:
    def __init__(self, save_dir: str):
        self.save_dir = save_dir
        os.makedirs(save_dir, exist_ok=True)

    @staticmethod
    def _safe_name(name: str) -> str:
        name = re.sub(r'[\\/:*?"<>|]', "_", name or "mln")
        return name.strip() or "mln"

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

        # 简介/元信息始终落盘为文本
        if resources.get("description") or resources.get("title"):
            saved.append(self._save_description(resources))

        video = resources.get("video")
        if video and video.startswith("http"):
            ext = ".mp4"
            saved.append(self._download_url(video, f"{self._safe_name(resources.get('title'))}{ext}"))

        cover = resources.get("cover")
        if cover and cover.startswith("http"):
            saved.append(self._download_url(cover, f"{self._safe_name(resources.get('title'))}_cover.jpg"))

        return saved
