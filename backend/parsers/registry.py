"""解析器注册表。

MVP 阶段先返回结构化占位结果；后续按平台接入真实解析
（如 yt-dlp / you-get 或各平台页面规则）。每个平台解析器
实现 parse(platform, url) -> dict，返回统一资源结构。
"""
from parsers import bilibili, douyin, kuaishou, xiaohongshu, twitch, reddit, tiktok

_REGISTRY = {
    "bilibili": bilibili,
    "douyin": douyin,
    "kuaishou": kuaishou,
    "xiaohongshu": xiaohongshu,
    "twitch": twitch,
    "reddit": reddit,
    "tiktok": tiktok,
}


def parse_page(platform: str, url: str) -> dict:
    parser = _REGISTRY.get(platform)
    if parser is None:
        return {"ok": False, "message": f"不支持的平台：{platform}", "resources": {}}
    try:
        resources = parser.parse(url)
        return {"ok": True, "platform": platform, "resources": resources}
    except Exception as exc:  # 解析异常不崩后端
        return {"ok": False, "message": str(exc), "resources": {}}
