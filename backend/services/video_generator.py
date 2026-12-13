"""HeyGen video pitch generation service.

Flow:
  1. POST /v2/video/generate with script + avatar_id → returns video_id
  2. Poll GET /v2/video/{video_id} every 30s until status == completed
  3. Store video_url + thumbnail_url in VideoAsset row

Set HEYGEN_API_KEY and HEYGEN_AVATAR_ID in .env to activate.
"""

import os
from typing import Optional, Tuple

from services import paid_api

HEYGEN_BASE = "https://api.heygen.com"
POLL_INTERVAL = 30  # seconds
MAX_POLLS = 40  # 20 minutes max wait


async def generate_video(
    script: str,
    avatar_id: Optional[str] = None,
    api_key: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Submit a video generation job to HeyGen.
    Returns (provider_video_id, None) immediately — caller should poll for completion.
    """
    key = api_key or os.environ.get("HEYGEN_API_KEY", "")
    av_id = avatar_id or os.environ.get("HEYGEN_AVATAR_ID", "")
    if not key:
        return None, "HEYGEN_API_KEY not configured"

    payload = {
        "video_inputs": [
            {
                "character": {"type": "avatar", "avatar_id": av_id, "avatar_style": "normal"},
                "voice": {"type": "text", "input_text": script, "voice_id": "en-US-JennyNeural"},
            }
        ],
        "dimension": {"width": 1280, "height": 720},
    }

    async with paid_api.client("heygen", "video", timeout=30) as client:
        resp = await client.post(
            f"{HEYGEN_BASE}/v2/video/generate",
            json=payload,
            headers={"X-Api-Key": key},
        )
        resp.raise_for_status()
        data = resp.json()

    video_id = data.get("data", {}).get("video_id")
    return video_id, None


async def poll_video_status(
    provider_video_id: str,
    api_key: Optional[str] = None,
) -> Tuple[str, Optional[str], Optional[str]]:
    """
    Poll HeyGen until the video is ready or failed.
    Returns (status, video_url, thumbnail_url).
    """
    key = api_key or os.environ.get("HEYGEN_API_KEY", "")
    if not key:
        return "FAILED", None, None

    async with paid_api.client("heygen", "video", timeout=15) as client:
        resp = await client.get(
            f"{HEYGEN_BASE}/v2/video/{provider_video_id}",
            headers={"X-Api-Key": key},
        )
        resp.raise_for_status()
        data = resp.json().get("data", {})

    status = data.get("status", "processing").upper()
    video_url = data.get("video_url")
    thumbnail_url = data.get("thumbnail_url")
    return status, video_url, thumbnail_url


def build_script(company_name: str, pain_point: str, cta: str = "dashboard_demo") -> str:
    cta_line = (
        "I'd love to show you a live demo of a dashboard we built for a similar situation."
        if cta == "dashboard_demo"
        else "I'd love to schedule a quick 15-minute strategy call to explore this together."
    )
    return (
        f"Hi, I'm reaching out because I noticed {company_name} is hiring "
        f"for a role that suggests you're dealing with {pain_point}. "
        f"We're a Microsoft-focused data boutique that has solved exactly this. "
        f"{cta_line} Does that sound useful?"
    )
