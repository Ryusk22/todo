# carbag

AIで生成した架空のキャラクターが、車の中から「カバンの中の1つ」を見せる縦型ショート動画を作り、
承認後に Instagram リール・YouTube ショート・TikTok へ出すパイプライン。アフィリエイト広告として運用する前提で、
「PR」「AI生成」の表示を動画・キャプション・各SNSの申告項目のすべてに入れる。

## 流れ

1. **生成**（毎日 17:23 JST、または手動実行）
   `config/products.yaml` から日替わりで商品を選ぶ → Claude が台本を書く → NG表現チェック →
   動画生成AI（Kling 4.0）で動画化 → 1080x1920 に整形し「PR」「AI生成」を全編に焼き込む
2. **承認待ち**
   動画をリリース `post-<ID>` に保存し、`[review] <ID>` という Issue を作る
3. **承認**
   Issue に `approved` ラベルを付けると投稿される（リポジトリのオーナー本人が付けた場合のみ）。
   ボツにするときは Issue を閉じる
4. **投稿**
   - Instagram: リールとして公開（AIラベル付き）
   - YouTube: ショートとして公開（合成コンテンツ・有料プロモーションを申告）
   - TikTok: **下書きを受信箱に送るところまで**。公開はアプリで行う（理由は下記）

## セットアップ

### 1. 商品とチャンネル設定

- `config/products.yaml`: 提携承認された商品だけを書く。`facts` には公式情報にある事実のみ
- `config/channel.yaml`: キャラクターの外見、お題、リンクまとめページのURL
- `carbag linkpage` で `docs/index.html`（プロフィールに貼る商品リンクまとめ）を生成できる

### 2. リポジトリのシークレットと変数

| 種類 | 名前 | 用途 |
|---|---|---|
| secret | `ANTHROPIC_API_KEY` | 台本生成（未設定なら固定の台本になる） |
| secret | `VIDEO_API_KEY` | Kling の API キー |
| variable | `VIDEO_PROVIDER` | `kling`（未設定なら `mock` = テストパターン動画） |
| secret | `IG_USER_ID`, `IG_ACCESS_TOKEN` | Instagram |
| variable | `IG_LOGIN` | `facebook` にするとタイアップ投稿ラベルも付ける |
| secret | `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` | YouTube |
| secret | `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `TIKTOK_REFRESH_TOKEN` | TikTok |
| secret | `GDRIVE_REFRESH_TOKEN`, `GDRIVE_FOLDER_ID` | 承認待ちの動画を Google ドライブにも置く（任意。スコープ `drive.file`。OAuth クライアントは `YT_CLIENT_ID` / `YT_CLIENT_SECRET` を共用、別にするなら `GDRIVE_CLIENT_ID` / `GDRIVE_CLIENT_SECRET`） |
| secret | `ADMIN_TOKEN` | 更新されたトークンをシークレットに書き戻すための GitHub トークン（Secrets の書き込み権限） |
| variable | `PLATFORMS` | 投稿先（既定 `instagram,youtube,tiktok`） |

スケジュール実行と Issue ラベルによる投稿は、ワークフローが**デフォルトブランチ**にあるときだけ動く。

### 3. ローカルで試す

```bash
pip install -e ".[dev]"
pytest -q
carbag generate --mock-script --provider mock   # APIキーなしで out/ に動画ができる
```

## 設計上の決めごとと根拠

確認日はいずれも 2026-12-03。

- **PR表示を全編と冒頭に入れる**: 景品表示法のステルスマーケティング規制（2023-10-01施行）の運用基準は、
  動画で表示が短時間・末尾のみの場合や、多数のハッシュタグに埋もれる場合を「明瞭でない例」としている。
  出典: 消費者庁 https://www.caa.go.jp/policies/policy/representation/fair_labeling/stealth_marketing/
- **キャラクターに使用体験を語らせない**: 化粧品の広告では、使用感の説明と「商品を説明・提示するだけ」を除き
  体験談的な広告は認められていない。出典: 厚生労働省「医薬品等適正広告基準の解説及び留意事項等について」(2017-09-29)
  https://www.mhlw.go.jp/file/06-Seisakujouhou-11120000-Iyakushokuhinkyoku/0000179263.pdf
  A8.net も嘘の体験談を禁止している。出典: https://www.a8.net/compliance/media-ng.php
  このため台本は「見せて、公式情報にある特徴を一言添える」だけにし、`compliance.py` が体験談・効能の断定を機械的に弾く。
- **AI生成の申告**: Instagram `is_ai_generated`、YouTube `status.containsSyntheticMedia` を投稿時に付ける。
  出典: https://developers.facebook.com/documentation/instagram-platform/changelog.md 、
  https://developers.google.com/youtube/v3/docs/videos
- **TikTok は下書きまで**: 監査を通っていないアプリは非公開投稿しかできず、自分用の投稿ツールは
  受け入れ対象外と書かれている。出典: https://developers.tiktok.com/doc/content-sharing-guidelines
- **A8.net**: 各SNSアカウントのサイト登録、SNS用リンクの使用、【PR】表記、投稿URLの提出が必要。
  出典: https://www.a8.net/compliance/prNotation-urlSubmission.php

## 未確認のこと

- 実際の API キーを使った動作確認はしていない（Kling・各SNSとも、テストは API の代役に対するもの）
- Kling の日本語の発話・口の動きの品質
- Instagram が GitHub リリースのダウンロードURL（リダイレクトあり）から動画を取得できるか
- `NG_PATTERNS` は明らかな表現を止めるだけで、法的な適合を保証しない。最終確認は承認時に人が行う
