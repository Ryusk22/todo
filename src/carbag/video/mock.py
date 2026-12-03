"""APIキーなしでパイプライン全体を試すためのダミー動画（テストパターン＋ビープ音）。"""

from __future__ import annotations

import subprocess

from .base import VideoRequest


class MockProvider:
    name = "mock"

    def generate(self, request: VideoRequest) -> None:
        d = str(request.duration_seconds)
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-f", "lavfi", "-i", f"testsrc2=size=720x1280:rate=24:duration={d}",
                "-f", "lavfi", "-i", f"sine=frequency=440:duration={d}",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                str(request.output),
            ],
            check=True,
        )  # fmt: skip
