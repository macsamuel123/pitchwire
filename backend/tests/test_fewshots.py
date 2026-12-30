"""The few-shot exporter (cli.fewshots): approved drafts become (input -> output) examples."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

import models
from cli import fewshots


def _lead(db: Session, status: models.LeadStatus, draft: str, company: str = "Acme Co") -> None:
    db.add(
        models.Lead(
            company_name=company,
            job_title="Data Engineer",
            source="manual",
            signal_category="HIRING",
            pain_point_summary="Quote requests pile up.",
            draft_pitch_text=draft,
            status=status,
            created_at=datetime.now(timezone.utc),
        )
    )
    db.commit()


def test_only_approved_pitches_exported(db: Session) -> None:
    _lead(db, models.LeadStatus.APPROVED, "Saw your posting — happy to help.")
    _lead(db, models.LeadStatus.SENT, "Following up on your role.")
    _lead(db, models.LeadStatus.DRAFT, "Unapproved draft.")
    _lead(db, models.LeadStatus.REJECTED, "Rejected draft.")

    rows = fewshots.collect(db, source="pitch")

    outputs = [r["output"] for r in rows]
    assert "Saw your posting — happy to help." in outputs
    assert "Following up on your role." in outputs
    assert "Unapproved draft." not in outputs
    assert "Rejected draft." not in outputs
    assert all(r["label"] == "approved" for r in rows)
    assert all(r["input"]["job_title"] == "Data Engineer" for r in rows)


def test_pii_is_masked(db: Session) -> None:
    _lead(db, models.LeadStatus.APPROVED, "Reach me at sam@acme.example or +1 604 555 0199.")

    rows = fewshots.collect(db, source="pitch")

    assert len(rows) == 1
    assert "sam@acme.example" not in rows[0]["output"]
    assert "[email]" in rows[0]["output"]
    assert "[phone]" in rows[0]["output"]


def test_include_rejected_adds_negatives(db: Session) -> None:
    _lead(db, models.LeadStatus.APPROVED, "Good one.")
    _lead(db, models.LeadStatus.REJECTED, "Bad one.")

    without = fewshots.collect(db, source="pitch")
    with_rej = fewshots.collect(db, source="pitch", include_rejected=True)

    assert len(without) == 1
    labels = {r["output"]: r["label"] for r in with_rej}
    assert labels == {"Good one.": "approved", "Bad one.": "rejected"}


def test_empty_when_no_approved(db: Session) -> None:
    _lead(db, models.LeadStatus.DRAFT, "Just a draft.")
    assert fewshots.collect(db, source="pitch") == []
