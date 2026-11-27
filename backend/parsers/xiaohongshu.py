from parsers.base import placeholder_resources


def parse(url: str) -> dict:
    # TODO: 接入小红书解析（笔记视频 / 封面 / 作者）
    return placeholder_resources(url, "小红书")
