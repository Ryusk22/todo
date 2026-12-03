from pathlib import Path

import pytest

from carbag import cli, compliance, render
from carbag.config import load_channel, load_products, pick_for_day
from carbag.linkpage import build_link_page
from carbag.store import load_meta

CONFIG = Path(__file__).parent.parent / "config"


@pytest.fixture
def channel():
    return load_channel(CONFIG)


def test_ng_expressions_are_caught():
    assert compliance.find_violations("これを使ってから肌がきれいになった")
    assert compliance.find_violations("シミが消える")
    assert compliance.find_violations("絶対おすすめ")
    assert compliance.find_violations("皮膚科医も推奨")
    assert not compliance.find_violations("これ、今日カバンに入れてきたやつ。無香料のリップバーム。")


def test_caption_always_carries_disclosures(channel):
    caption = compliance.build_caption("【PR】本文です", ["#リップ", "PR", "カバンの中身"], channel)
    assert caption.startswith("【PR】本文です")
    assert caption.count("【PR】") == 1
    assert caption.count("#PR") == 1
    assert "#AI生成" in caption
    assert channel.disclosure.caption_note in caption
    assert channel.link_page_url in caption
    assert compliance.check_caption(caption, channel) == []
    assert compliance.check_caption("ただの本文", channel)


def test_rotation_covers_every_product(channel):
    products = load_products(CONFIG)
    picked = {pick_for_day(products, channel.themes, d)[0].id for d in range(len(products))}
    assert picked == {p.id for p in products}
    _, theme = pick_for_day(products, ["今持ってる{category}を見せて"], 0)
    assert "{" not in theme


def test_link_page_marks_links_as_sponsored(channel):
    html = build_link_page(load_products(CONFIG), channel)
    assert html.count('rel="sponsored nofollow noopener"') == len(load_products(CONFIG))
    assert "【PR】" in html


def test_generate_end_to_end_with_mock(tmp_path):
    code = cli.main(
        ["--config", str(CONFIG), "generate", "--mock-script", "--provider", "mock",
         "--out", str(tmp_path), "--post-id", "t1", "--product", "sample-lip"]
    )  # fmt: skip
    assert code == 0
    info = render.probe(tmp_path / "t1" / "final.mp4")
    assert (info["width"], info["height"]) == (1080, 1920)
    assert info["has_audio"]
    assert 7.5 < info["duration"] < 8.5
    meta = load_meta(tmp_path / "t1")
    assert meta.product_id == "sample-lip"
    assert meta.caption.startswith("【PR】")
