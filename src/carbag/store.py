from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel


class PostMeta(BaseModel):
    post_id: str
    product_id: str
    product_name: str
    theme: str
    provider: str
    hook_text: str
    spoken_line: str
    video_prompt: str
    caption: str
    title: str
    results: dict[str, str] = {}


def save_meta(post_dir: Path, meta: PostMeta) -> None:
    (post_dir / "meta.json").write_text(meta.model_dump_json(indent=2), encoding="utf-8")


def load_meta(post_dir: Path) -> PostMeta:
    return PostMeta.model_validate_json((post_dir / "meta.json").read_text(encoding="utf-8"))
