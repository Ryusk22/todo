"""Kling 4.0 (Kuaishou) の Omni 動画生成 API。

仕様の出典（2026-12-03 時点の公式ドキュメント）:
  https://kling.ai/document-api/api/video/4-0/video-omni.md
  https://kling.ai/document-api/api/get-started/authentication.md
"""

from __future__ import annotations

import os
import time

import requests

from .base import VideoRequest

BASE_URL = "https://api-singapore.klingai.com"
POLL_INTERVAL = 10
TIMEOUT_SECONDS = 20 * 60


class KlingError(RuntimeError):
    pass


class KlingProvider:
    name = "kling"

    def __init__(self, api_key: str | None = None, resolution: str | None = None, session=None, sleep=time.sleep):
        self.api_key = api_key or os.environ.get("VIDEO_API_KEY") or os.environ.get("KLING_API_KEY")
        if not self.api_key:
            raise KlingError("Kling の API キーがありません（VIDEO_API_KEY を設定してください）")
        self.resolution = resolution or os.environ.get("KLING_RESOLUTION") or "1080p"
        self.http = session or requests.Session()
        self.sleep = sleep

    def _call(self, method: str, path: str, **kwargs) -> dict:
        response = self.http.request(
            method,
            BASE_URL + path,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            timeout=60,
            **kwargs,
        )
        try:
            body = response.json()
        except ValueError:
            raise KlingError(f"Kling API が JSON 以外を返しました (HTTP {response.status_code})") from None
        if body.get("code") != 0:
            raise KlingError(f"Kling API エラー code={body.get('code')}: {body.get('message')}")
        return body["data"]

    def build_body(self, request: VideoRequest) -> dict:
        names = [*request.element_ids, *request.reference_image_urls]
        prompt = request.prompt
        if names:
            # 参照素材は @名前 でプロンプトから指す仕様
            hints = {"Woman": "The woman is @Woman.", "Product": "The product she holds up is @Product."}
            prompt += " " + " ".join(hints.get(n, f"Use @{n} as a reference.") for n in names)
        contents: list[dict] = [{"type": "prompt", "text": prompt}]
        for name, element_id in request.element_ids.items():
            contents.append({"type": "element", "element_id": element_id, "id": name})
        for name, url in request.reference_image_urls.items():
            contents.append({"type": "refer_image", "url": url, "id": name})
        return {
            "contents": contents,
            "settings": {
                "audio": "native",
                "resolution": self.resolution,
                "aspect_ratio": "9:16",
                "duration": request.duration_seconds,
            },
            "options": {"watermark_info": {"enabled": False}},
        }

    def generate(self, request: VideoRequest) -> None:
        task_id = self._call("POST", "/omni-video/kling-4.0", json=self.build_body(request))["id"]

        deadline = time.monotonic() + TIMEOUT_SECONDS
        while True:
            task = self._call("GET", "/tasks", params={"task_ids": task_id})[0]
            status = task["status"]
            if status == "succeeded":
                break
            if status == "failed":
                raise KlingError(f"動画生成に失敗しました: {task.get('message')}")
            if time.monotonic() > deadline:
                raise KlingError(f"動画生成がタイムアウトしました (task_id={task_id})")
            self.sleep(POLL_INTERVAL)

        url = next((o["url"] for o in task.get("outputs", []) if o.get("type") == "video"), None)
        if not url:
            raise KlingError("生成結果に動画がありません")
        with self.http.get(url, stream=True, timeout=300) as download:
            download.raise_for_status()
            with open(request.output, "wb") as f:
                for chunk in download.iter_content(1 << 20):
                    f.write(chunk)
