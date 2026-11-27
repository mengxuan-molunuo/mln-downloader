from parsers.base import placeholder_resources


def parse(url: str) -> dict:
    # TODO: 接入抖音解析（注意签名与反爬，优先复用成熟解析库）
    return placeholder_resources(url, "抖音")
