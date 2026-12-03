"""YouTube ショート投稿（YouTube Data API v3 videos.insert、再開可能アップロード）。

仕様の出典（2026-12-03 時点）:
  https://developers.google.com/youtube/v3/docs/videos/insert
  https://developers.google.com/youtube/v3/docs/videos
縦型・3分以内の動画は自動的にショートとして扱われる（API 側に指定項目はない）。
"""

from __future__ import annotations

from pathlib import Path

import requests

from ..store import PostMeta
from .base import PublishError, require_env

UPLOAD_URL = "https://youtube.googleapis.com/upload/youtube/v3/videos"
TOKEN_URL = "https://oauth2.googleapis.com/token"


class YouTubePublisher:
    def __init__(self, session=None):
        self.http = session or requests.Session()

    def build_metadata(self, meta: PostMeta) -> dict:
        return {
            "snippet": {"title": meta.title[:100], "description": meta.caption[:5000], "categoryId": "22"},
            "status": {
                "privacyStatus": "public",
                "selfDeclaredMadeForKids": False,
                # AI生成（改変・合成コンテンツ）であることの申告
                "containsSyntheticMedia": True,
            },
            # 有料プロモーションを含むことの申告
            "paidProductPlacementDetails": {"hasPaidProductPlacement": True},
        }

    def publish(self, video: Path, meta: PostMeta, video_url: str | None) -> str:
        client_id, client_secret, refresh = require_env("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")
        token = self.http.post(
            TOKEN_URL,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh,
                "grant_type": "refresh_token",
            },
            timeout=60,
        ).json()
        if "access_token" not in token:
            raise PublishError(f"YouTube の認証に失敗: {token.get('error_description') or token.get('error')}")
        auth = {"Authorization": f"Bearer {token['access_token']}"}

        size = video.stat().st_size
        start = self.http.post(
            UPLOAD_URL,
            params={"uploadType": "resumable", "part": "snippet,status,paidProductPlacementDetails"},
            headers={**auth, "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)},
            json=self.build_metadata(meta),
            timeout=60,
        )
        if start.status_code != 200 or "Location" not in start.headers:
            raise PublishError(f"YouTube アップロード開始に失敗 (HTTP {start.status_code}): {start.text[:300]}")

        with open(video, "rb") as f:
            done = self.http.put(
                start.headers["Location"],
                headers={**auth, "Content-Type": "video/mp4", "Content-Length": str(size)},
                data=f,
                timeout=600,
            )
        if done.status_code not in (200, 201):
            raise PublishError(f"YouTube アップロードに失敗 (HTTP {done.status_code}): {done.text[:300]}")
        return f"https://www.youtube.com/shorts/{done.json()['id']}"
