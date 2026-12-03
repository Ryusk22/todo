from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol

from ..store import PostMeta


class PublishError(RuntimeError):
    pass


class Publisher(Protocol):
    def publish(self, video: Path, meta: PostMeta, video_url: str | None) -> str:
        """投稿し、結果（URL など）を1行の文字列で返す。"""


def require_env(*names: str) -> list[str]:
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        raise PublishError("未設定のシークレット: " + ", ".join(missing))
    return [os.environ[n] for n in names]


def record_rotated_secret(name: str, value: str) -> None:
    """更新されたトークンを、ワークフローがシークレットに書き戻せるようファイルに残す。"""
    path = os.environ.get("CARBAG_ROTATED_SECRETS")
    if not path:
        return
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf-8") as f:
        f.write(f"{name}={value}\n")
