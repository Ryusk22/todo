"""投稿文・台本の機械チェック。

ここで止めるのは「明らかにまずい表現」だけで、法的な適合を保証するものではない。
最終判断は承認ステップで人が行う。
"""

from __future__ import annotations

import re

from .config import Channel

# 化粧品・日用品の広告で問題になりやすい断定・効能表現、および
# 実在しない人物の「体験談」と読める表現。
NG_PATTERNS: list[tuple[str, str]] = [
    (r"治[るりっ]|完治|治療", "治療効果の表現"),
    (r"効[くきい]|効果(が|を|抜群|あり)", "効能効果の断定"),
    (r"シミ.{0,4}消|シワ.{0,4}(消|なくな)|若返|アンチエイジング|美白になる", "効能効果の断定"),
    (r"痩せ|ダイエット効果", "痩身効果の表現"),
    (r"絶対|必ず|100\s*[%％]|間違いな", "断定・保証表現"),
    (r"最安|日本一|世界一|No\.?\s*1|ナンバーワン|業界初", "根拠が必要な最上級表現"),
    (r"医師|医者|皮膚科|専門家.{0,4}(推奨|おすすめ|監修)", "専門家の推奨表現"),
    (r"副作用(が|は)?(ない|なし)|安全性.{0,4}保証", "安全性の保証表現"),
    (r"(使って|使い始めて|塗って|飲んで).{0,12}(なった|なりました|変わった|変わりました|良くな)", "体験談と読める表現"),
    (r"愛用して.{0,6}(年|ヶ月|か月|カ月)|リピ(買い|ート).{0,6}(回|本|個)目", "体験談と読める表現"),
]


def find_violations(*texts: str) -> list[str]:
    found: list[str] = []
    for text in texts:
        for pattern, reason in NG_PATTERNS:
            m = re.search(pattern, text)
            if m:
                found.append(f"{reason}: 「{m.group(0)}」")
    return found


def build_caption(body: str, hashtags: list[str], channel: Channel) -> str:
    """PR表記とAI生成の断り書きを必ず含むキャプションを組み立てる。"""
    body = body.strip()
    body = re.sub(r"^【PR】\s*", "", body)
    tags = ["#PR", "#AI生成"]
    for tag in hashtags:
        tag = "#" + tag.strip().lstrip("#＃").replace(" ", "")
        if len(tag) > 1 and tag not in tags:
            tags.append(tag)
    return "\n".join(
        [
            f"【PR】{body}",
            "",
            f"商品リンクはプロフィールから → {channel.link_page_url}",
            "",
            channel.disclosure.caption_note,
            "",
            " ".join(tags),
        ]
    )


def check_caption(caption: str, channel: Channel) -> list[str]:
    problems = []
    if not caption.startswith("【PR】"):
        problems.append("キャプション冒頭に【PR】がありません")
    if "#PR" not in caption:
        problems.append("#PR がありません")
    if channel.disclosure.caption_note not in caption:
        problems.append("AI生成・広告の断り書きがありません")
    return problems
