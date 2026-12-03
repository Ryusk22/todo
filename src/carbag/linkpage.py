"""プロフィールに貼る「商品リンクまとめページ」を products.yaml から作る。"""

from __future__ import annotations

from html import escape

from .config import Channel, Product


def build_link_page(products: list[Product], channel: Channel) -> str:
    items = "\n".join(
        f'      <li><a href="{escape(p.affiliate_url, quote=True)}" rel="sponsored nofollow noopener" target="_blank">'
        f"<span class=\"brand\">{escape(p.brand)}</span>{escape(p.name)}</a></li>"
        for p in products
    )
    return f"""<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(channel.character.name)} | 紹介した商品</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 0; padding: 24px 16px; background: #faf8f5; color: #222; }}
    main {{ max-width: 480px; margin: 0 auto; }}
    h1 {{ font-size: 1.3rem; }}
    .note {{ font-size: .85rem; background: #fff; border: 1px solid #ddd; border-radius: 8px; padding: 12px; }}
    ul {{ list-style: none; padding: 0; }}
    li a {{ display: block; padding: 14px 16px; margin: 10px 0; background: #fff; border: 1px solid #ddd;
            border-radius: 12px; color: inherit; text-decoration: none; }}
    .brand {{ display: block; font-size: .75rem; color: #777; }}
  </style>
</head>
<body>
  <main>
    <h1>動画で紹介した商品</h1>
    <p class="note">【PR】このページのリンクはアフィリエイト広告です。{escape(channel.disclosure.caption_note.lstrip("※"))}</p>
    <ul>
{items}
    </ul>
  </main>
</body>
</html>
"""
