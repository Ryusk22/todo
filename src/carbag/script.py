"""台本（セリフ・動画プロンプト・キャプション）を Claude で生成する。"""

from __future__ import annotations

from pydantic import BaseModel, Field

from .compliance import find_violations
from .config import Channel, Product

MODEL = "claude-opus-5-5"
MAX_ATTEMPTS = 3


class Script(BaseModel):
    hook_text: str = Field(description="動画冒頭に表示する短いテロップ（日本語・20文字以内）")
    spoken_line: str = Field(description="キャラクターが話すセリフ（日本語・40文字以内・1〜2文）")
    video_prompt: str = Field(description="動画生成モデルに渡す英語のプロンプト")
    caption_body: str = Field(description="投稿キャプションの本文（日本語・120文字以内）")
    hashtags: list[str] = Field(description="ハッシュタグ（# なし、3〜6個）")


SYSTEM = """\
あなたは日本語のショート動画の構成作家です。AIで生成した架空のキャラクターが、
車の中から持ち物を1つ見せる8秒程度の縦型動画の台本を書きます。
この動画はアフィリエイト広告で、「PR」「AI生成」と明示して投稿されます。

守ること:
- 商品について言ってよいのは、与えられた「商品の事実」に書かれている内容だけです。
  書かれていない成分・効能・価格・受賞歴・比較を足さないでください。
- 架空のキャラクターなので、使用体験の結果（肌がこうなった、何年使っている等）は語らせません。
  「これ、今日カバンに入れてきたやつ」のように、見せて特徴を一言添えるだけにします。
- 効能効果の断定、「絶対」「必ず」「No.1」などの表現、医師や専門家の推奨は書きません。
- 実在の人物・有名人・他社ブランドへの言及はしません。
- video_prompt は英語で、与えられたキャラクターの外見とシーン設定をそのまま含め、
  カメラ、動き、商品を手に持ってカメラに見せる動作、話すセリフ（日本語のまま引用符で）を
  具体的に書きます。画面内に文字やロゴを生成させる指示は入れません。
"""


def _user_prompt(product: Product, theme: str, channel: Channel, feedback: list[str]) -> str:
    facts = "\n".join(f"- {f}" for f in product.facts)
    text = f"""\
お題（動画冒頭のテロップの元になる問いかけ）: {theme}

キャラクター名: {channel.character.name}
キャラクターの外見（video_prompt にそのまま入れる）: {channel.character.appearance}
シーン設定（video_prompt にそのまま入れる）: {channel.scene.setting}
動画の長さ: {channel.scene.duration_seconds}秒

商品名: {product.name}
ブランド: {product.brand}
カテゴリ: {product.category}
商品の事実:
{facts}
"""
    if feedback:
        text += "\n前回の案は次の表現が理由で不採用でした。これらを避けて書き直してください:\n"
        text += "\n".join(f"- {f}" for f in feedback)
    return text


def generate_script(product: Product, theme: str, channel: Channel, client=None) -> Script:
    if client is None:
        import anthropic

        client = anthropic.Anthropic()

    feedback: list[str] = []
    for _ in range(MAX_ATTEMPTS):
        response = client.messages.parse(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM,
            messages=[{"role": "user", "content": _user_prompt(product, theme, channel, feedback)}],
            output_format=Script,
        )
        if response.stop_reason == "refusal":
            raise RuntimeError("台本の生成がモデルに拒否されました")
        script = response.parsed_output
        if script is None:
            raise RuntimeError(f"台本を解析できませんでした (stop_reason={response.stop_reason})")
        feedback = find_violations(script.hook_text, script.spoken_line, script.caption_body)
        if not feedback:
            return script
    raise RuntimeError("NG表現を含まない台本を作れませんでした: " + " / ".join(feedback))


def mock_script(product: Product, theme: str, channel: Channel) -> Script:
    """APIキーなしで動作確認するための固定台本。"""
    return Script(
        hook_text=theme[:20],
        spoken_line=f"これ、{product.name}。今日カバンに入れてきたやつ。",
        video_prompt=(
            f"{channel.character.appearance}, {channel.scene.setting}. "
            f"She smiles, holds up a {product.category} product to the camera and says "
            f"in Japanese: 「これ、{product.name}。今日カバンに入れてきたやつ。」"
        ),
        caption_body=f"{theme}と聞いてみたら、{product.brand}の{product.name}が出てきました。",
        hashtags=[product.category, "カバンの中身", "whatsinmybag"],
    )
