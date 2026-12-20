"""Narration audio and a title-card video for approved blog posts (M29)."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from consultancy.loader import get_config
from fakes import http as fake_http
from fakes.llm import fake_llm
from services import media

HAS_FFMPEG = shutil.which("ffmpeg") is not None and Path(media.FONT).exists()


def _voice_calls() -> list[dict]:  # type: ignore[type-arg]
    return [c for c in fake_http.fake_calls if c["provider"] == "elevenlabs"]


@pytest.fixture(autouse=True)
def _clear() -> Iterator[None]:
    fake_http.fake_calls.clear()
    yield
    fake_http.fake_calls.clear()
    fake_http.fake_audio[0] = b"ID3fake-audio"


@pytest.fixture
def real_audio(tmp_path: Path) -> bytes:
    """One second of silent MP3, made with ffmpeg, as the fake voice service's answer."""
    if not HAS_FFMPEG:
        pytest.skip("ffmpeg and the title font are needed to build a video")
    out = tmp_path / "silence.mp3"
    subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi",
         "-i", "anullsrc=r=44100:cl=mono", "-t", "1", "-q:a", "9", str(out)],
        check=True,
    )  # fmt: skip
    data = out.read_bytes()
    fake_http.fake_audio[0] = data
    return data


@pytest.fixture
def no_video(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stand in for ffmpeg where a test is about the flow, not the video file."""
    monkeypatch.setattr(media, "build_video", lambda audio, title, company: b"fake-mp4")


def _approved_post(client: TestClient) -> dict:  # type: ignore[type-arg]
    post = client.post("/content/draft", json={}).json()
    return client.post(f"/content/{post['id']}/approve").json()  # type: ignore[no-any-return]


def _approved_script(client: TestClient) -> dict:  # type: ignore[type-arg]
    post = _approved_post(client)
    row = client.post(f"/content/{post['id']}/media").json()
    return client.post(f"/content/media/{row['id']}/approve").json()  # type: ignore[no-any-return]


def test_m29_c1_a_script_is_written_only_for_an_approved_post(client: TestClient) -> None:
    post = client.post("/content/draft", json={}).json()
    assert client.post(f"/content/{post['id']}/media").status_code == 409
    client.post(f"/content/{post['id']}/approve")
    row = client.post(f"/content/{post['id']}/media").json()
    assert row["status"] == "draft" and row["script"].startswith("A fake narration")
    assert row["has_audio"] is False and row["has_video"] is False
    prompt = str([c for c in fake_llm.calls if c["feature"] == "content_narration"][-1]["prompt"])
    assert post["title"] in prompt
    assert str(get_config().company.content.media.words) in prompt
    assert _voice_calls() == [], "writing a script pays for no audio"


def test_m29_c2_no_audio_before_the_script_is_approved(client: TestClient, no_video: None) -> None:
    post = _approved_post(client)
    row = client.post(f"/content/{post['id']}/media").json()
    assert client.post(f"/content/media/{row['id']}/produce").status_code == 409
    assert _voice_calls() == []
    client.post(f"/content/media/{row['id']}/approve")
    made = client.post(f"/content/media/{row['id']}/produce").json()
    assert made["status"] == "produced" and made["has_audio"] and made["has_video"]
    (call,) = _voice_calls()
    assert call["method"] == "POST" and "demo-voice-id" in call["url"]
    assert client.post(f"/content/media/{row['id']}/produce").status_code == 409
    assert len(_voice_calls()) == 1, "audio is paid for once"


def test_m29_c3_editing_the_script_clears_the_audio_and_video(
    client: TestClient, no_video: None
) -> None:
    row = _approved_script(client)
    client.post(f"/content/media/{row['id']}/produce")
    edited = client.put(f"/content/media/{row['id']}", json={"script": "A new script."}).json()
    assert edited["status"] == "draft"
    assert edited["has_audio"] is False and edited["has_video"] is False
    assert client.get(f"/content/media/{row['id']}/video").status_code == 404
    assert client.put(f"/content/media/{row['id']}", json={"script": " "}).status_code == 422
    too_long = {"script": "x" * (media.SCRIPT_MAX_CHARS + 1)}
    assert client.put(f"/content/media/{row['id']}", json=too_long).status_code == 422


def test_m29_c4_the_final_video_is_approved_last_and_downloads(
    client: TestClient, no_video: None
) -> None:
    row = _approved_script(client)
    assert client.post(f"/content/media/{row['id']}/final").status_code == 409
    client.post(f"/content/media/{row['id']}/produce")
    final = client.post(f"/content/media/{row['id']}/final").json()
    assert final["status"] == "final"
    video = client.get(f"/content/media/{row['id']}/video")
    assert video.status_code == 200
    assert video.headers["content-type"] == "video/mp4" and video.content == b"fake-mp4"
    audio = client.get(f"/content/media/{row['id']}/audio")
    assert audio.headers["content-type"] == "audio/mpeg"
    assert client.get("/content/media/999/audio").status_code == 404


def test_m29_c5_a_voice_refusal_goes_back_to_approved_with_the_reason(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, no_video: None
) -> None:
    row = _approved_script(client)
    original = fake_http.FakeHttpClient.request

    async def refusing(self, method, url, **kwargs):  # type: ignore[no-untyped-def]
        if self.provider == "elevenlabs":
            return httpx.Response(
                401, json={"detail": "bad key"}, request=httpx.Request(method, url)
            )
        return await original(self, method, url, **kwargs)

    monkeypatch.setattr(fake_http.FakeHttpClient, "request", refusing)
    assert client.post(f"/content/media/{row['id']}/produce").status_code == 502
    back = client.get("/content/").json()["posts"][0]["media"][0]
    assert back["status"] == "approved" and "HTTP 401" in back["error"]
    assert back["has_audio"] is False


def test_m29_c5_a_failed_video_build_keeps_the_audio_and_can_be_retried(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    row = _approved_script(client)

    def broken(audio: bytes, title: str, company: str) -> bytes:
        raise subprocess.CalledProcessError(1, "ffmpeg")

    monkeypatch.setattr(media, "build_video", broken)
    assert client.post(f"/content/media/{row['id']}/produce").status_code == 502
    back = client.get("/content/").json()["posts"][0]["media"][0]
    assert back["status"] == "approved" and back["has_audio"] and not back["has_video"]
    monkeypatch.setattr(media, "build_video", lambda audio, title, company: b"fake-mp4")
    assert client.post(f"/content/media/{row['id']}/produce").json()["status"] == "produced"


def test_m29_c6_elevenlabs_must_be_on_the_media_allow_list(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, no_video: None
) -> None:
    from services import providers

    row = _approved_script(client)
    real = providers.allowed
    monkeypatch.setattr(providers, "allowed", lambda kind: [] if kind == "media" else real(kind))
    assert client.post(f"/content/media/{row['id']}/produce").status_code == 403
    assert _voice_calls() == []
    back = client.get("/content/").json()["posts"][0]["media"][0]
    assert back["status"] == "approved"


def test_m29_c7_media_off_is_a_409_with_no_calls(client: TestClient, config_override) -> None:  # type: ignore[no-untyped-def]
    post = _approved_post(client)
    config_override("acme_legal_ops")
    assert client.post(f"/content/{post['id']}/media").status_code == 409
    assert client.get("/content/").json()["media_enabled"] is False
    assert [c for c in fake_llm.calls if c["feature"] == "content_narration"] == []


def test_m29_c8_the_voice_call_counts_toward_the_daily_cap(
    client: TestClient, db, no_video: None
) -> None:  # type: ignore[no-untyped-def]
    import models

    row = _approved_script(client)
    client.post(f"/content/media/{row['id']}/produce")
    usage = db.query(models.ApiUsage).filter(models.ApiUsage.provider == "elevenlabs").all()
    assert [u.feature for u in usage] == ["media"]


def test_m29_c9_a_real_video_is_built_with_ffmpeg(client: TestClient, real_audio: bytes) -> None:
    row = _approved_script(client)
    made = client.post(f"/content/media/{row['id']}/produce").json()
    assert made["status"] == "produced"
    video = client.get(f"/content/media/{row['id']}/video").content
    assert video[4:8] == b"ftyp", "an MP4 file"
    assert made["video_bytes"] == len(video) > 1000


def test_m29_c9_title_text_with_filter_characters_is_safe(real_audio: bytes) -> None:
    """Titles reach ffmpeg through files, so quotes, colons and commas can't break the filter."""
    video = media.build_video(real_audio, "It's 50%: a, b; c 'quoted' \\\\ [x]", "Co: Inc.")
    assert video[4:8] == b"ftyp"
