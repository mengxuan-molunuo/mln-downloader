from parsers.base import placeholder_resources


def parse(url: str) -> dict:
    # TODO: 确认“Reel”具体平台后接入（候选：Instagram Reels）
    return placeholder_resources(url, "Reel")
