from pathlib import Path

import pytest

from carbag import cli, compliance, render
from carbag.config import load_channel, load_products, pick_for_day
from carbag.linkpage import build_link_page
from carbag.store import load_meta

CONFIG = Path(__file__).parent.parent / "config"


@pytest.fixture
def channel():
    return load_channel(CONFIG)


def test_ng_expressions_are_caught():
    assert compliance.find_violations("これを使ってから肌がきれいになった")
    assert compliance.find_violations("シミが消える")
    assert compliance.find_violations("絶対おすすめ")
    assert compliance.find_violations("皮膚科医も推奨")
    assert not compliance.find_violations("これ、今日カバンに入れてきたやつ。無香料のリップバーム。")


def test_caption_always_carries_disclosures(channel):
    caption = compliance.build_caption("【PR】本文です", ["#リップ", "PR", "カバンの中身"], channel)
    assert caption.startswith("【PR】本文です")
    assert caption.count("【PR】") == 1
    assert caption.count("#PR") == 1
    assert "#AI生成" in caption
    assert channel.disclosure.caption_note in caption
    assert channel.link_page_url in caption
    assert compliance.check_caption(caption, channel) == []
    assert compliance.check_caption("ただの本文", channel)


def test_rotation_covers_every_product(channel):
    products = load_products(CONFIG)
    picked = {pick_for_day(products, channel.themes, d)[0].id for d in range(len(products))}
    assert picked == {p.id for p in products}
    _, theme = pick_for_day(products, ["今持ってる{category}を見せて"], 0)
    assert "{" not in theme


def test_link_page_marks_links_as_sponsored(channel):
    html = build_link_page(load_products(CONFIG), channel)
    assert html.count('rel="sponsored nofollow noopener"') == len(load_products(CONFIG))
    assert "【PR】" in html


def test_generate_end_to_end_with_mock(tmp_path):
    code = cli.main(
        ["--config", str(CONFIG), "generate", "--mock-script", "--provider", "mock",
         "--out", str(tmp_path), "--post-id", "t1", "--product", "sample-lip"]
    )  # fmt: skip
    assert code == 0
    info = render.probe(tmp_path / "t1" / "final.mp4")
    assert (info["width"], info["height"]) == (1080, 1920)
    assert info["has_audio"]
    assert 7.5 < info["duration"] < 8.5
    meta = load_meta(tmp_path / "t1")
    assert meta.product_id == "sample-lip"
    assert meta.caption.startswith("【PR】")


class FakeResponse:
    def __init__(self, body=None, content=b""):
        self._body, self._content, self.status_code = body, content, 200

    def json(self):
        return self._body

    def raise_for_status(self):
        pass

    def iter_content(self, _size):
        yield self._content

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeKling:
    def __init__(self, statuses):
        self.statuses = list(statuses)
        self.created = None

    def request(self, method, url, **kw):
        assert kw["headers"]["Authorization"] == "Bearer k"
        if method == "POST":
            assert url.endswith("/omni-video/kling-4.0")
            self.created = kw["json"]
            return FakeResponse({"code": 0, "data": {"id": "t1", "status": "submitted"}})
        assert kw["params"] == {"task_ids": "t1"}
        status = self.statuses.pop(0)
        task = {"id": "t1", "status": status, "message": "blocked"}
        if status == "succeeded":
            task["outputs"] = [{"type": "video", "url": "https://cdn.example/v.mp4"}]
        return FakeResponse({"code": 0, "data": [task]})

    def get(self, url, **kw):
        assert url == "https://cdn.example/v.mp4"
        return FakeResponse(content=b"mp4-bytes")


def _kling_request(tmp_path):
    from carbag.video import VideoRequest

    return VideoRequest(
        prompt="She says hi.", duration_seconds=8, output=tmp_path / "raw.mp4",
        reference_image_urls={"Product": "https://img.example/p.png"}, element_ids={"Woman": "e9"},
    )  # fmt: skip


def test_kling_polls_until_done_and_downloads(tmp_path):
    from carbag.video.kling import KlingProvider

    http = FakeKling(["submitted", "processing", "succeeded"])
    KlingProvider(api_key="k", session=http, sleep=lambda _s: None).generate(_kling_request(tmp_path))
    assert (tmp_path / "raw.mp4").read_bytes() == b"mp4-bytes"
    body = http.created
    assert body["settings"] == {"audio": "native", "resolution": "1080p", "aspect_ratio": "9:16", "duration": 8}
    assert "@Woman" in body["contents"][0]["text"] and "@Product" in body["contents"][0]["text"]
    assert {"type": "element", "element_id": "e9", "id": "Woman"} in body["contents"]
    assert {"type": "refer_image", "url": "https://img.example/p.png", "id": "Product"} in body["contents"]


def test_kling_reports_failure_reason(tmp_path):
    from carbag.video.kling import KlingError, KlingProvider

    provider = KlingProvider(api_key="k", session=FakeKling(["failed"]), sleep=lambda _s: None)
    with pytest.raises(KlingError, match="blocked"):
        provider.generate(_kling_request(tmp_path))


class Recorder:
    """投稿先 API の代役。呼び出しを記録し、用意した応答を順に返す。"""

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def _next(self, method, url, kw):
        self.calls.append((method, url, kw))
        reply = self.replies.pop(0)
        response = FakeResponse(reply.get("json"))
        response.status_code = reply.get("status", 200)
        response.headers = reply.get("headers", {})
        response.text = ""
        return response

    def request(self, method, url, **kw):
        return self._next(method, url, kw)

    def post(self, url, **kw):
        return self._next("POST", url, kw)

    def put(self, url, **kw):
        return self._next("PUT", url, kw)


@pytest.fixture
def post(tmp_path):
    from carbag.store import PostMeta

    video = tmp_path / "final.mp4"
    video.write_bytes(b"x" * 10)
    meta = PostMeta(
        post_id="p", product_id="a", product_name="n", theme="t", provider="mock", hook_text="h",
        spoken_line="s", video_prompt="v", caption="【PR】本文 #PR", title="【PR】h",
    )  # fmt: skip
    return video, meta


def test_instagram_marks_reel_as_ai_generated(post, monkeypatch):
    from carbag.publish.instagram import InstagramPublisher

    monkeypatch.setenv("IG_USER_ID", "42")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "tok")
    monkeypatch.setenv("IG_LOGIN", "facebook")
    http = Recorder([
        {"json": {"id": "c1"}}, {"json": {"status_code": "IN_PROGRESS"}}, {"json": {"status_code": "FINISHED"}},
        {"json": {"id": "m1"}}, {"json": {"permalink": "https://www.instagram.com/reel/x/"}},
    ])  # fmt: skip
    url = InstagramPublisher(session=http, sleep=lambda _s: None).publish(post[0], post[1], "https://v.example/f.mp4")
    assert url == "https://www.instagram.com/reel/x/"
    method, endpoint, kw = http.calls[0]
    assert endpoint == "https://graph.facebook.com/v27.0/42/media"
    assert kw["params"]["media_type"] == "REELS"
    assert kw["params"]["is_ai_generated"] == "true"
    assert kw["params"]["is_paid_partnership"] == "true"
    assert kw["params"]["caption"].startswith("【PR】")
    assert http.calls[3][2]["params"]["creation_id"] == "c1"


def test_youtube_declares_synthetic_and_paid_promotion(post, monkeypatch):
    from carbag.publish.youtube import YouTubePublisher

    for name in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
        monkeypatch.setenv(name, "x")
    http = Recorder([
        {"json": {"access_token": "at"}},
        {"headers": {"Location": "https://upload.example/session"}},
        {"json": {"id": "vid1"}},
    ])  # fmt: skip
    assert YouTubePublisher(session=http).publish(post[0], post[1], None) == "https://www.youtube.com/shorts/vid1"
    body = http.calls[1][2]["json"]
    assert body["status"]["containsSyntheticMedia"] is True
    assert body["status"]["privacyStatus"] == "public"
    assert body["paidProductPlacementDetails"] == {"hasPaidProductPlacement": True}
    assert http.calls[2][1] == "https://upload.example/session"


def test_tiktok_sends_draft_and_records_rotated_token(post, monkeypatch, tmp_path):
    from carbag.publish.tiktok import TikTokPublisher

    for name in ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET"):
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv("TIKTOK_REFRESH_TOKEN", "old")
    rotated = tmp_path / "rotated.env"
    monkeypatch.setenv("CARBAG_ROTATED_SECRETS", str(rotated))
    http = Recorder([
        {"json": {"access_token": "at", "refresh_token": "new"}},
        {"json": {"data": {"publish_id": "pid", "upload_url": "https://up.example/u"}, "error": {"code": "ok"}}},
        {"status": 201},
        {"json": {"data": {"status": "SEND_TO_USER_INBOX"}, "error": {"code": "ok"}}},
    ])  # fmt: skip
    result = TikTokPublisher(session=http, sleep=lambda _s: None).publish(post[0], post[1], None)
    assert "受信箱" in result
    assert http.calls[1][1].endswith("/post/publish/inbox/video/init/")
    assert http.calls[2][2]["headers"]["Content-Range"] == "bytes 0-9/10"
    assert rotated.read_text() == "TIKTOK_REFRESH_TOKEN=new\n"


def test_publish_skips_platforms_already_posted(post, monkeypatch, capsys):
    from carbag.store import save_meta

    video, meta = post
    channel = load_channel(CONFIG)
    meta.caption = compliance.build_caption("本文", [], channel)
    meta.results = {"youtube": "https://www.youtube.com/shorts/done"}
    save_meta(video.parent, meta)
    monkeypatch.delenv("IG_USER_ID", raising=False)
    code = cli.main(["--config", str(CONFIG), "publish", str(video.parent), "--platforms", "youtube,instagram"])
    assert code == 1  # instagram はシークレット未設定で失敗、youtube は再投稿しない
    assert "IG_USER_ID" in capsys.readouterr().err
    assert load_meta(video.parent).results == {"youtube": "https://www.youtube.com/shorts/done"}


def test_drive_upload_puts_video_in_folder(post, monkeypatch):
    from carbag import drive

    monkeypatch.setenv("YT_CLIENT_ID", "cid")
    monkeypatch.setenv("YT_CLIENT_SECRET", "cs")
    monkeypatch.setenv("GDRIVE_REFRESH_TOKEN", "rt")
    monkeypatch.setenv("GDRIVE_FOLDER_ID", "folder1")
    monkeypatch.delenv("GDRIVE_CLIENT_ID", raising=False)
    http = Recorder([
        {"json": {"access_token": "at"}},
        {"headers": {"Location": "https://upload.example/d"}},
        {"json": {"id": "f1", "webViewLink": "https://drive.google.com/file/d/f1/view"}},
    ])  # fmt: skip
    assert drive.upload(post[0], "p.mp4", session=http) == "https://drive.google.com/file/d/f1/view"
    assert http.calls[0][2]["data"]["client_id"] == "cid"
    assert http.calls[1][2]["json"] == {"name": "p.mp4", "parents": ["folder1"]}
    assert http.calls[2][1] == "https://upload.example/d"


def test_generate_accepts_hand_made_video(tmp_path, capsys):
    from carbag.video import VideoRequest
    from carbag.video.mock import MockProvider

    hand_made = tmp_path / "from_web.mp4"
    MockProvider().generate(VideoRequest(prompt="", duration_seconds=5, output=hand_made))
    base = ["--config", str(CONFIG), "generate", "--mock-script", "--out", str(tmp_path), "--post-id", "m1"]
    assert cli.main([*base, "--script-only"]) == 0
    assert "[動画プロンプト]" in capsys.readouterr().out
    assert not (tmp_path / "m1" / "final.mp4").exists()

    assert cli.main([*base, "--raw-video", str(hand_made)]) == 0
    assert load_meta(tmp_path / "m1").provider == "manual"
    assert 4.5 < render.probe(tmp_path / "m1" / "final.mp4")["duration"] < 5.5
