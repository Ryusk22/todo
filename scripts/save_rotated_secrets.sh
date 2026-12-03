#!/usr/bin/env bash
# 更新されたトークンをリポジトリのシークレットに書き戻す。
# ADMIN_TOKEN（シークレットの書き込み権限を持つトークン）が必要。
set -euo pipefail
file="${CARBAG_ROTATED_SECRETS:?}"
[ -s "$file" ] || exit 0
if [ -z "${ADMIN_TOKEN:-}" ]; then
  echo "::warning::トークンが更新されましたが ADMIN_TOKEN が無いため保存できません。次回の実行で認証に失敗する可能性があります。"
  exit 0
fi
while IFS='=' read -r name value; do
  [ -n "$name" ] || continue
  echo "::add-mask::$value"
  GH_TOKEN="$ADMIN_TOKEN" gh secret set "$name" --body "$value" --repo "$GITHUB_REPOSITORY"
  echo "$name を更新しました"
done < "$file"
rm -f "$file"
