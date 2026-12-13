"""Owner alert when a budget cap trips.

The payload holds only run_id, run_name, cap, spent_micros and limit_micros, never any lead,
contact or company data. It is always logged at ERROR, and POSTed to OWNER_ALERT_WEBHOOK_URL
when that is set. This module and ``services/paid_api.py`` are the only httpx users.
"""

from __future__ import annotations

import logging
import os
from typing import TypedDict

import httpx

logger = logging.getLogger(__name__)

ALERT_TIMEOUT_SECONDS = 5.0


class OwnerAlert(TypedDict):
    run_id: int
    run_name: str
    cap: str
    spent_micros: int
    limit_micros: int


def owner_alert(payload: OwnerAlert) -> None:
    logger.error("Budget cap tripped: %s", dict(payload))
    url = os.environ.get("OWNER_ALERT_WEBHOOK_URL", "").strip()
    if not url:
        return
    try:
        httpx.post(url, json=dict(payload), timeout=ALERT_TIMEOUT_SECONDS)
    except httpx.HTTPError:
        logger.exception("Owner alert webhook failed")
