"""Instagram リール投稿（Instagram Graph API）。

仕様の出典（2026-12-03 時点）:
  https://developers.facebook.com/docs/instagram-platform/content-publishing
  https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media

IG_LOGIN=facebook（Facebook ログイン・Facebook ページ連携あり）のときだけ
「タイアップ投稿」ラベル（is_paid_partnership）を付けられる。
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import requests

from ..store import PostMeta
from .base import PublishError, record_rotated_secret, require_env

API_VERSION = "v27.0"
POLL_INTERVAL = 20
POLL_ATTEMPTS = 30


def _host() -> str:
    return "graph.facebook.com" if os.environ.get("IG_LOGIN") == "facebook" else "graph.instagram.com"


class InstagramPublisher:
    def __init__(self, session=None, sleep=time.sleep):
        self.http = session or requests.Session()
        self.sleep = sleep

    def _call(self, method: str, path: str, token: str, **params) -> dict:
        response = self.http.request(
            method, f"https://{_host()}/{API_VERSION}/{path}", params={**params, "access_token": token}, timeout=60
        )
        body = response.json()
        if "error" in body:
            raise PublishError(f"Instagram API エラー: {body['error'].get('message')}")
        return body

    def publish(self, video: Path, meta: PostMeta, video_url: str | None) -> str:
        user_id, token = require_env("IG_USER_ID", "IG_ACCESS_TOKEN")
        if not video_url:
            raise PublishError("Instagram への投稿には動画の公開URL（--video-url）が必要です")

        params = {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": meta.caption,
            "share_to_feed": "true",
            "is_ai_generated": "true",
        }
        if os.environ.get("IG_LOGIN") == "facebook":
            params["is_paid_partnership"] = "true"
        container = self._call("POST", f"{user_id}/media", token, **params)["id"]

        for _ in range(POLL_ATTEMPTS):
            status = self._call("GET", container, token, fields="status_code")["status_code"]
            if status == "FINISHED":
                break
            if status in ("ERROR", "EXPIRED"):
                raise PublishError(f"Instagram 側の動画処理に失敗しました: {status}")
            self.sleep(POLL_INTERVAL)
        else:
            raise PublishError("Instagram 側の動画処理が時間内に終わりませんでした")

        media_id = self._call("POST", f"{user_id}/media_publish", token, creation_id=container)["id"]
        return self._call("GET", media_id, token, fields="permalink").get("permalink", media_id)


def refresh_token(session=None) -> None:
    """60日で切れる長期トークンを延長する（Instagram ログインの場合のみ）。"""
    (token,) = require_env("IG_ACCESS_TOKEN")
    http = session or requests.Session()
    body = http.get(
        "https://graph.instagram.com/refresh_access_token",
        params={"grant_type": "ig_refresh_token", "access_token": token},
        timeout=60,
    ).json()
    if "access_token" not in body:
        raise PublishError(f"Instagram トークンの更新に失敗: {body.get('error', {}).get('message')}")
    record_rotated_secret("IG_ACCESS_TOKEN", body["access_token"])
