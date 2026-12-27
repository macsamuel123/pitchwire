"""What the Overview page shows (M30): real counts, signals and system status.

Status lines report only whether something is configured or on, never a key or address.
"""

from __future__ import annotations

import os
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

import models
import runtime
from consultancy.loader import get_config
from services import credentials, followups, replies


def _flag(name: str) -> bool:
    return os.environ.get(name, "false").strip().lower() == "true"


def _set(*names: str) -> bool:
    return all(credentials.get(n) for n in names)


def stats(db: Session) -> dict[str, int]:
    rows = db.query(models.Lead.status, func.count()).group_by(models.Lead.status).all()
    counts = {status.value.lower(): count for status, count in rows}
    return {
        "total": db.query(func.count(models.Lead.id)).scalar() or 0,
        "draft": counts.get("draft", 0),
        "approved": counts.get("approved", 0),
        "rejected": counts.get("rejected", 0),
        "sent": counts.get("sent", 0),
        "filtered": db.query(func.count(models.NoiseGateLog.id)).scalar() or 0,
    }


def signals(db: Session) -> list[dict[str, Any]]:
    """Lead counts per configured signal category; unknown keys count as the fallback."""
    cfg = get_config().signals
    known = {c.key for c in cfg.categories}
    counts: dict[str, int] = {c.key: 0 for c in cfg.categories}
    rows = (
        db.query(models.Lead.signal_category, func.count())
        .group_by(models.Lead.signal_category)
        .all()
    )
    for key, count in rows:
        if key is None:
            continue
        counts[key if key in known else cfg.fallback_category] += count
    return [
        {"key": c.key, "label": c.label, "color": c.color, "count": counts[c.key]}
        for c in cfg.categories
    ]


def _last_run(db: Session, name: str) -> models.Run | None:
    return (
        db.query(models.Run).filter(models.Run.name == name).order_by(models.Run.id.desc()).first()
    )


def system(db: Session) -> list[dict[str, Any]]:
    fake = runtime.fake_providers()
    company = get_config().company
    scheduler = _flag("SCHEDULER_ENABLED")
    last_search = _last_run(db, "cron:job_search") or _last_run(db, "api:search")
    llm_ready = fake or _set("ANTHROPIC_API_KEY")
    smtp_ready = fake or _set("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD")
    sender_ready = bool(company.sender.email and company.sender.postal_address)
    imap_ready = _set("IMAP_HOST", "IMAP_USER", "IMAP_PASSWORD")
    llm_gate = get_config().signals.noise_gate.llm_layer.enabled

    def line(key: str, label: str, state: str, detail: str) -> dict[str, Any]:
        return {"key": key, "label": label, "state": state, "detail": detail}

    return [
        line(
            "search",
            "Job search",
            "ok" if scheduler else "off",
            ("Runs every 6 hours" if scheduler else "Manual only (scheduler off)")
            + (f"; last run {last_search.status}" if last_search else "; never run"),
        ),
        line(
            "noise_gate",
            "Noise gate",
            "ok",
            "Rules and blacklist, plus the AI check" if llm_gate else "Rules and blacklist",
        ),
        line(
            "writer",
            "Pitch writer",
            "ok" if llm_ready else "warn",
            # A key being set doesn't prove it works; Settings → Connections → Test does (M57).
            ("Fake model (test mode)" if fake else "Key set; test it in Settings → Connections")
            if llm_ready
            else "No model key set",
        ),
        line(
            "email",
            "Email sending",
            "ok" if smtp_ready and sender_ready else "warn",
            ("Fake mailbox (test mode)" if fake else "Ready")
            if smtp_ready and sender_ready
            else ("Sender details missing in config" if smtp_ready else "Mailbox not set"),
        ),
        line(
            "inbox",
            "Reply inbox",
            "ok" if imap_ready else "off",
            "Checked every 15 minutes"
            if imap_ready and scheduler
            else ("Ready" if imap_ready else "Not set"),
        ),
    ]


def overview(db: Session) -> dict[str, Any]:
    s = stats(db)
    due, _ = followups.due(db)
    waiting = (
        db.query(func.count(models.Outreach.id))
        .filter(
            models.Outreach.step > 0,
            models.Outreach.outreach_status == models.OutreachStatus.PENDING,
        )
        .scalar()
        or 0
    )
    return {
        "stats": s,
        "actions": {
            "drafts_to_review": s["draft"],
            # Follow-ups to draft now plus drafts waiting for approval.
            "followups_due": len(due) + waiting,
            "unread_replies": replies.unread_count(db),
            "filtered": s["filtered"],
        },
        "signals": signals(db),
        "system": system(db),
    }
