"""承認待ちの動画を Google ドライブに置く（スマホの Drive アプリで確認するため）。

Drive API v3 の再開可能アップロードを使う。OAuth クライアントは YouTube 用と共用でき、
スコープ https://www.googleapis.com/auth/drive.file を付けたリフレッシュトークンが必要。
"""

from __future__ import annotations

import os
from pathlib import Path

import requests

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files"


class DriveError(RuntimeError):
    pass


def _env(name: str, fallback: str | None = None) -> str:
    value = os.environ.get(name) or (os.environ.get(fallback) if fallback else None)
    if not value:
        raise DriveError(f"未設定のシークレット: {name}")
    return value


def upload(video: Path, name: str, session=None) -> str:
    """動画をアップロードし、ブラウザ・アプリで開けるURLを返す。"""
    http = session or requests.Session()
    token = http.post(
        TOKEN_URL,
        data={
            "client_id": _env("GDRIVE_CLIENT_ID", "YT_CLIENT_ID"),
            "client_secret": _env("GDRIVE_CLIENT_SECRET", "YT_CLIENT_SECRET"),
            "refresh_token": _env("GDRIVE_REFRESH_TOKEN"),
            "grant_type": "refresh_token",
        },
        timeout=60,
    ).json()
    if "access_token" not in token:
        raise DriveError(f"Google の認証に失敗: {token.get('error_description') or token.get('error')}")
    auth = {"Authorization": f"Bearer {token['access_token']}"}

    size = video.stat().st_size
    start = http.post(
        UPLOAD_URL,
        params={"uploadType": "resumable", "fields": "id,webViewLink"},
        headers={**auth, "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)},
        json={"name": name, "parents": [_env("GDRIVE_FOLDER_ID")]},
        timeout=60,
    )
    if start.status_code != 200 or "Location" not in start.headers:
        raise DriveError(f"ドライブへのアップロード開始に失敗 (HTTP {start.status_code}): {start.text[:300]}")
    with open(video, "rb") as f:
        done = http.put(
            start.headers["Location"],
            headers={**auth, "Content-Type": "video/mp4", "Content-Length": str(size)},
            data=f,
            timeout=600,
        )
    if done.status_code not in (200, 201):
        raise DriveError(f"ドライブへのアップロードに失敗 (HTTP {done.status_code}): {done.text[:300]}")
    body = done.json()
    return body.get("webViewLink") or f"https://drive.google.com/file/d/{body['id']}/view"
