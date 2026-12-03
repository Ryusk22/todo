from __future__ import annotations

from .base import Publisher

__all__ = ["Publisher", "get_publisher"]


def get_publisher(name: str) -> Publisher:
    if name == "instagram":
        from .instagram import InstagramPublisher

        return InstagramPublisher()
    if name == "youtube":
        from .youtube import YouTubePublisher

        return YouTubePublisher()
    if name == "tiktok":
        from .tiktok import TikTokPublisher

        return TikTokPublisher()
    raise ValueError(f"未対応の投稿先: {name}")
