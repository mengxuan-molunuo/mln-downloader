"""版本线与平台清单配置。

构建国内版 / 国外版 / 通用版时，按 REGION 过滤前端可见平台，
后端解析注册表同步裁剪。
"""

REGION = "universal"  # cn | global | universal

PLATFORMS = {
    "cn": ["bilibili", "douyin", "kuaishou", "xiaohongshu"],
    "global": ["twitch", "reddit", "tiktok"],
}


def enabled_platforms() -> list:
    if REGION == "cn":
        return PLATFORMS["cn"]
    if REGION == "global":
        return PLATFORMS["global"]
    return PLATFORMS["cn"] + PLATFORMS["global"]
