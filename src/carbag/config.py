from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel


class Product(BaseModel):
    id: str
    name: str
    brand: str
    category: str
    affiliate_url: str
    facts: list[str]
    # 商品写真の公開URL（動画生成の参照画像。使用許諾のある画像のみ）
    image_url: str | None = None


class Character(BaseModel):
    name: str
    appearance: str
    # 動画生成サービス側で登録したキャラクターのID（Kling の Element ID）
    element_id: str | None = None


class Scene(BaseModel):
    setting: str
    duration_seconds: int = 8


class Disclosure(BaseModel):
    overlay_pr: str = "PR"
    overlay_ai: str = "AI生成"
    caption_note: str


class Channel(BaseModel):
    character: Character
    scene: Scene
    themes: list[str]
    link_page_url: str
    disclosure: Disclosure


def load_products(config_dir: Path) -> list[Product]:
    data = yaml.safe_load((config_dir / "products.yaml").read_text(encoding="utf-8"))
    products = [Product(**p) for p in data["products"]]
    ids = [p.id for p in products]
    if len(ids) != len(set(ids)):
        raise ValueError("products.yaml に重複した id があります")
    return products


def load_channel(config_dir: Path) -> Channel:
    data = yaml.safe_load((config_dir / "channel.yaml").read_text(encoding="utf-8"))
    return Channel(**data)


def pick_for_day(products: list[Product], themes: list[str], day_index: int) -> tuple[Product, str]:
    """日付の通し番号から商品とお題を決める（商品とお題の組み合わせが順に一巡する）。"""
    product = products[day_index % len(products)]
    theme = themes[(day_index // len(products) + day_index) % len(themes)]
    return product, theme.format(category=product.category)
