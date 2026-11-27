from parsers.base import placeholder_resources


def parse(url: str) -> dict:
    # TODO: 接入 bilibili 页面解析（cid / bvid / 封面 / 作者 / 简介）
    return placeholder_resources(url, "bilibili")
