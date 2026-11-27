"""各平台解析器共享的占位实现。"""


def placeholder_resources(url: str, platform_label: str) -> dict:
    """返回统一结构的空占位资源，待接入真实解析规则后替换。"""
    return {
        "author": "",
        "title": "",
        "description": "",
        "cover": "",
        "video": "",
        "category": platform_label,
        "source_url": url,
    }
