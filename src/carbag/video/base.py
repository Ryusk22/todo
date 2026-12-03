from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass
class VideoRequest:
    prompt: str
    duration_seconds: int
    output: Path
    # 参照素材。キーはプロンプト内での呼び名（"Woman" / "Product"）。
    # 対応していないプロバイダは無視する。
    reference_image_urls: dict[str, str] = field(default_factory=dict)
    element_ids: dict[str, str] = field(default_factory=dict)


class VideoProvider(Protocol):
    name: str

    def generate(self, request: VideoRequest) -> None:
        """request.output に縦型の mp4 を書き出す。"""
