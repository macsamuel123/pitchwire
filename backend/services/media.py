"""Narration and a simple video for approved blog posts (M29).

1. A person asks for narration: one model call writes a short spoken script.
2. The person edits and approves the script. Nothing is paid for before this.
3. "Make audio and video" turns the approved script into speech (ElevenLabs, through
   ``paid_api`` with the ``media`` feature and allow-list kind) and builds an MP4 locally with
   ffmpeg: a title card with the narration. Editing the script afterwards clears both.
4. The person watches it and approves the final video, which can then be downloaded.
"""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import tempfile
import textwrap
from pathlib import Path

from sqlalchemy import update
from sqlalchemy.orm import Session

import models
import runtime
from consultancy.loader import get_config
from services import content, credentials, llm, paid_api, prompts
from services.budget import utcnow
from services.errors import IllegalTransition, ProviderError

logger = logging.getLogger(__name__)

PROVIDER = "elevenlabs"
TTS_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
DRAFT, APPROVED, REJECTED, PRODUCING, PRODUCED, FINAL = (
    "draft",
    "approved",
    "rejected",
    "producing",
    "produced",
    "final",
)
SCRIPT_MAX_CHARS = 4000
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FFMPEG_TIMEOUT_SECONDS = 120


class MediaDisabled(RuntimeError):
    """Media is off or has no key. Maps to HTTP 409."""


class MediaNotFound(LookupError):
    """No such media item. Maps to HTTP 404."""


def settings():  # type: ignore[no-untyped-def]
    return get_config().company.content.media


def for_post(db: Session, post_id: int) -> list[models.ContentMedia]:
    return (
        db.query(models.ContentMedia)
        .filter(models.ContentMedia.content_post_id == post_id)
        .order_by(models.ContentMedia.id.desc())
        .all()
    )


def get(db: Session, media_id: int) -> models.ContentMedia:
    row = db.get(models.ContentMedia, media_id)
    if row is None:
        raise MediaNotFound(f"media {media_id} not found")
    return row


def _enabled() -> None:
    if not get_config().company.content.enabled or not settings().enabled:
        raise MediaDisabled("Audio and video are off in this deployment's config")


def draft_script(db: Session, post: models.ContentPost) -> models.ContentMedia:
    """Write a narration script for an approved or published post. Needs a run scope."""
    _enabled()
    if post.status not in (content.APPROVED, content.PUBLISHED):
        raise IllegalTransition("Approve the blog post before making narration from it")
    prompt = prompts.render(
        "content_narration.j2",
        company=get_config().company,
        title=post.title,
        summary=post.summary,
        body=post.body_markdown,
        words=settings().words,
    )
    db.commit()
    script = llm.complete("content_narration", prompt, max_tokens=settings().words * 3).strip()
    if not script:
        raise ProviderError("The model returned an empty script")
    now = utcnow()
    row = models.ContentMedia(
        content_post_id=post.id,
        script=script[:SCRIPT_MAX_CHARS],
        status=DRAFT,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    return row


def edit(db: Session, row: models.ContentMedia, script: str) -> None:
    """Change the script. Any audio and video made from the old script are cleared."""
    script = script.strip()
    if not script:
        raise ValueError("script is required")
    if len(script) > SCRIPT_MAX_CHARS:
        raise ValueError(f"script is longer than {SCRIPT_MAX_CHARS} characters")
    if row.status in (REJECTED, PRODUCING):
        raise IllegalTransition(f"A {row.status} script can't be edited")
    if script == row.script:
        return
    row.script = script
    row.audio = row.video = None
    row.status = DRAFT
    row.error = None
    row.updated_at = utcnow()
    db.commit()


def review_script(db: Session, row: models.ContentMedia, approve: bool) -> None:
    if row.status != DRAFT:
        raise IllegalTransition(f"Only a draft script can be reviewed; this one is {row.status}")
    row.status = APPROVED if approve else REJECTED
    row.updated_at = utcnow()
    db.commit()


def _claim(db: Session, row: models.ContentMedia) -> bool:
    result = db.execute(
        update(models.ContentMedia)
        .where(models.ContentMedia.id == row.id, models.ContentMedia.status == APPROVED)
        .values(status=PRODUCING, updated_at=utcnow())
    )
    db.commit()
    db.refresh(row)
    return bool(result.rowcount)  # type: ignore[attr-defined]


def produce(db: Session, row: models.ContentMedia, post: models.ContentPost) -> None:
    """Make the audio and the video from an approved script. Needs a run scope."""
    _enabled()
    key = credentials.get("ELEVENLABS_API_KEY")
    if not key and not runtime.fake_providers():
        raise MediaDisabled("Set ELEVENLABS_API_KEY to make audio")
    if row.status != APPROVED:
        raise IllegalTransition(f"Approve the script first; this one is {row.status}")
    if not _claim(db, row):
        raise IllegalTransition("This audio is already being made")
    cfg = settings()
    try:
        response = asyncio.run(
            paid_api.request(
                PROVIDER,
                paid_api.MEDIA,
                "POST",
                TTS_URL.format(voice_id=cfg.voice_id),
                params={"output_format": "mp3_44100_128"},
                json={"text": row.script, "model_id": cfg.model_id},
                headers={"xi-api-key": key, "Accept": "audio/mpeg"},
                timeout=120,
            )
        )
    except paid_api.NetworkError as exc:
        _back(db, row, f"Couldn't reach the voice service ({type(exc).__name__}).")
        raise ProviderError("Couldn't reach the voice service") from exc
    except Exception:
        _back(db, row, "Stopped before any audio was made.")
        raise
    if response.status_code >= 400 or not response.content:
        _back(db, row, f"The voice service refused it (HTTP {response.status_code}).")
        raise ProviderError(f"The voice service refused the script (HTTP {response.status_code})")
    audio = response.content
    try:
        video = build_video(audio, post.title, get_config().company.name)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        logger.warning("Video build failed: %s", type(exc).__name__)
        row.audio = audio
        _back(db, row, "The audio is ready but the video couldn't be built. Try again.")
        raise ProviderError("The video couldn't be built") from exc
    row.audio, row.video = audio, video
    row.status = PRODUCED
    row.error = None
    row.updated_at = utcnow()
    db.commit()


def _back(db: Session, row: models.ContentMedia, message: str) -> None:
    """Return a failed production to approved so a person can try again."""
    row.status = APPROVED
    row.error = message
    row.updated_at = utcnow()
    db.commit()


def approve_final(db: Session, row: models.ContentMedia) -> None:
    if row.status != PRODUCED:
        raise IllegalTransition(f"There's no finished video to approve; this one is {row.status}")
    row.status = FINAL
    row.updated_at = utcnow()
    db.commit()


def _title_lines(title: str) -> str:
    return "\n".join(textwrap.wrap(title, width=30)[:4])


def build_video(audio: bytes, title: str, company: str) -> bytes:
    """A 1280x720 MP4: the title and company on a plain card, with the narration."""
    font = os.environ.get("MEDIA_FONT_PATH", FONT)
    if not Path(font).exists():
        raise ValueError(f"font not found: {font}")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "audio.mp3").write_bytes(audio)
        (folder / "title.txt").write_text(_title_lines(title), encoding="utf-8")
        (folder / "company.txt").write_text(company[:60], encoding="utf-8")
        # Text comes from files (textfile=), so nothing in it is parsed by the filter.
        drawtext = (
            f"drawtext=fontfile={font}:textfile=title.txt:fontcolor=white:fontsize=56:"
            "line_spacing=14:x=(w-text_w)/2:y=(h-text_h)/2-40,"
            f"drawtext=fontfile={font}:textfile=company.txt:fontcolor=0x9aa4b2:fontsize=30:"
            "x=(w-text_w)/2:y=h-120"
        )
        command = [
            "ffmpeg", "-nostdin", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=0x0b1220:s=1280x720:r=5",
            "-i", "audio.mp3",
            "-vf", drawtext,
            "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-shortest", "-movflags", "+faststart",
            "video.mp4",
        ]  # fmt: skip
        subprocess.run(
            command,
            cwd=folder,
            check=True,
            capture_output=True,
            timeout=FFMPEG_TIMEOUT_SECONDS,
        )
        return (folder / "video.mp4").read_bytes()


def as_dict(row: models.ContentMedia) -> dict[str, object]:
    return {
        "id": row.id,
        "content_post_id": row.content_post_id,
        "script": row.script,
        "status": row.status,
        "has_audio": row.audio is not None,
        "has_video": row.video is not None,
        "audio_bytes": len(row.audio) if row.audio else 0,
        "video_bytes": len(row.video) if row.video else 0,
        "error": row.error,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }
