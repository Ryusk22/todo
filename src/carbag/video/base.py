from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass
class VideoRequest:
    prompt: str
    duration_seconds: int
    output: Path
    # 任意の参照画像（キャラクター・商品）。対応していないプロバイダは無視する。
    reference_images: tuple[Path, ...] = ()


class VideoProvider(Protocol):
    name: str

    def generate(self, request: VideoRequest) -> None:
        """request.output に縦型の mp4 を書き出す。"""
