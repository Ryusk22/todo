"""生成された動画を投稿用に整える（縦1080x1920に統一し、PR・AI生成の表示を焼き込む）。"""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path


def find_font() -> str:
    env = os.environ.get("CARBAG_FONT")
    if env:
        return env
    out = subprocess.run(
        ["fc-match", "-f", "%{file}", ":lang=ja"], capture_output=True, text=True, check=True
    ).stdout.strip()
    if not out:
        raise RuntimeError("日本語フォントが見つかりません。CARBAG_FONT にフォントファイルを指定してください")
    return out


def _esc(path: str) -> str:
    return path.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def render_final(
    raw: Path, final: Path, *, overlay_pr: str, overlay_ai: str, hook_text: str, hook_seconds: float = 2.5
) -> None:
    font = _esc(find_font())
    with tempfile.TemporaryDirectory() as tmp:
        files = {}
        for key, text in {"pr": overlay_pr, "ai": overlay_ai, "hook": hook_text}.items():
            p = Path(tmp) / f"{key}.txt"
            p.write_text(text, encoding="utf-8")
            files[key] = _esc(str(p))

        box = "box=1:boxcolor=black@0.55:boxborderw=14"
        vf = ",".join(
            [
                "scale=1080:1920:force_original_aspect_ratio=increase",
                "crop=1080:1920",
                "setsar=1",
                # 広告であること・AI生成であることは全編に表示する
                f"drawtext=fontfile='{font}':textfile='{files['pr']}':fontsize=44:fontcolor=white:{box}:x=40:y=150",
                f"drawtext=fontfile='{font}':textfile='{files['ai']}':fontsize=44:fontcolor=white:{box}:x=w-tw-40:y=150",
                f"drawtext=fontfile='{font}':textfile='{files['hook']}':fontsize=64:fontcolor=white:{box}"
                f":x=(w-tw)/2:y=h*0.72:enable='lt(t,{hook_seconds})'",
            ]
        )
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
            "-vf", vf,
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
            "-movflags", "+faststart",
            str(final),
        ]  # fmt: skip
        subprocess.run(cmd, check=True)


def probe(path: Path) -> dict:
    import json

    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    data = json.loads(out)
    video = next(s for s in data["streams"] if s["codec_type"] == "video")
    return {
        "width": video["width"],
        "height": video["height"],
        "duration": float(data["format"]["duration"]),
        "has_audio": any(s["codec_type"] == "audio" for s in data["streams"]),
    }
