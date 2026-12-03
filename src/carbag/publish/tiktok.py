"""TikTok への下書き送信（Content Posting API の inbox アップロード）。

TikTok は監査を通っていないアプリからの公開投稿を認めておらず、自分用の投稿ツールは
監査対象外とされているため、API では「下書きを受信箱に送る」ところまでを行う。
公開は TikTok アプリで、AI生成ラベルと「コンテンツの情報開示」を設定して行う。

仕様の出典（2026-12-03 時点）:
  https://developers.tiktok.com/doc/content-posting-api-reference-upload-video
  https://developers.tiktok.com/doc/content-posting-api-media-transfer-guide
  https://developers.tiktok.com/doc/content-sharing-guidelines
"""

from __future__ import annotations

import time
from pathlib import Path

import requests

from ..store import PostMeta
from .base import PublishError, record_rotated_secret, require_env

API = "https://open.tiktokapis.com/v2"
MAX_SINGLE_UPLOAD = 64 * 1024 * 1024
POLL_INTERVAL = 10
POLL_ATTEMPTS = 30


class TikTokPublisher:
    def __init__(self, session=None, sleep=time.sleep):
        self.http = session or requests.Session()
        self.sleep = sleep

    def _access_token(self) -> str:
        key, secret, refresh = require_env("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN")
        body = self.http.post(
            f"{API}/oauth/token/",
            data={"client_key": key, "client_secret": secret, "grant_type": "refresh_token", "refresh_token": refresh},
            timeout=60,
        ).json()
        if "access_token" not in body:
            raise PublishError(f"TikTok の認証に失敗: {body.get('error_description') or body.get('error')}")
        if body.get("refresh_token") and body["refresh_token"] != refresh:
            # リフレッシュトークンは更新のたびに入れ替わることがある
            record_rotated_secret("TIKTOK_REFRESH_TOKEN", body["refresh_token"])
        return body["access_token"]

    def _post(self, path: str, token: str, payload: dict) -> dict:
        body = self.http.post(
            f"{API}{path}",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
            json=payload,
            timeout=60,
        ).json()
        error = body.get("error") or {}
        if error.get("code") not in (None, "ok"):
            raise PublishError(f"TikTok API エラー {error.get('code')}: {error.get('message')}")
        return body["data"]

    def publish(self, video: Path, meta: PostMeta, video_url: str | None) -> str:
        size = video.stat().st_size
        if size > MAX_SINGLE_UPLOAD:
            raise PublishError("動画が大きすぎます（64MB 以下のみ対応）")
        token = self._access_token()

        init = self._post(
            "/post/publish/inbox/video/init/",
            token,
            {"source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}},
        )
        with open(video, "rb") as f:
            put = self.http.put(
                init["upload_url"],
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(size),
                    "Content-Range": f"bytes 0-{size - 1}/{size}",
                },
                data=f,
                timeout=600,
            )
        if put.status_code not in (200, 201):
            raise PublishError(f"TikTok へのアップロードに失敗 (HTTP {put.status_code})")

        for _ in range(POLL_ATTEMPTS):
            status = self._post("/post/publish/status/fetch/", token, {"publish_id": init["publish_id"]})
            if status["status"] == "SEND_TO_USER_INBOX":
                return "下書きをTikTokの受信箱に送信済み（アプリで AI生成ラベルと情報開示を設定して公開）"
            if status["status"] == "FAILED":
                raise PublishError(f"TikTok 側の処理に失敗: {status.get('fail_reason')}")
            self.sleep(POLL_INTERVAL)
        raise PublishError("TikTok 側の処理が時間内に終わりませんでした")
