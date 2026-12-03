from __future__ import annotations

from .base import VideoProvider, VideoRequest

__all__ = ["VideoProvider", "VideoRequest", "get_provider"]


def get_provider(name: str) -> VideoProvider:
    if name == "mock":
        from .mock import MockProvider

        return MockProvider()
    if name == "kling":
        from .kling import KlingProvider

        return KlingProvider()
    raise ValueError(f"未対応の動画生成プロバイダ: {name}")
