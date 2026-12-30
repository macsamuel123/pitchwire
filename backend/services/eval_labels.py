"""Eval labels (M65): the operator's correct answer for a lead, stored per workspace.

Collected by reviewing leads in the dashboard, so the eval set builds itself. The eval harness
reads these alongside ``eval/leads.jsonl`` (``as_eval_leads``). A label is validated against the
active scoring pack and the signal categories when it is saved, exactly like a config eval lead,
so a bad value is rejected and a later config edit that strips a tier or signal just drops the
stale label from the eval instead of breaking the run.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from consultancy.loader import ConsultancyConfig
from consultancy.schema import EvalLead


class EvalLabelInvalid(Exception):
    """The tier or signal isn't one the current config can produce; the message says which."""


def active_tiers(config: ConsultancyConfig) -> list[str]:
    pack = next((p for p in config.scoring.packs if p.id == config.scoring.active_pack), None)
    return [t.label for t in pack.tiers] if pack else []


def signal_keys(config: ConsultancyConfig) -> list[str]:
    return [c.key for c in config.signals.categories]


def get(db: Session, lead_id: int) -> models.EvalLabel | None:
    return db.execute(
        select(models.EvalLabel).where(models.EvalLabel.lead_id == lead_id)
    ).scalar_one_or_none()


def set_label(
    db: Session, lead_id: int, expected_tier: str, expected_signal: str, config: ConsultancyConfig
) -> models.EvalLabel:
    """Create or update the label for one lead, after checking it against the config."""
    tiers = active_tiers(config)
    if expected_tier not in tiers:
        raise EvalLabelInvalid(
            f"expected_tier {expected_tier!r} is not a tier of the active pack ({', '.join(tiers)})"
        )
    keys = signal_keys(config)
    if expected_signal not in keys:
        raise EvalLabelInvalid(
            f"expected_signal {expected_signal!r} is not a signal category ({', '.join(keys)})"
        )
    row = get(db, lead_id)
    now = datetime.now(timezone.utc)
    if row is None:
        row = models.EvalLabel(
            lead_id=lead_id,
            expected_tier=expected_tier,
            expected_signal=expected_signal,
            updated_at=now,
        )
        db.add(row)
    else:
        row.expected_tier = expected_tier
        row.expected_signal = expected_signal
        row.updated_at = now
    db.commit()
    return row


def as_eval_leads(db: Session, config: ConsultancyConfig) -> list[EvalLead]:
    """The dashboard labels, joined to their leads, as harness eval leads. Labels whose tier or
    signal the current config can no longer produce are skipped, not raised."""
    tiers = set(active_tiers(config))
    keys = set(signal_keys(config))
    rows = db.execute(
        select(models.EvalLabel, models.Lead)
        .join(models.Lead, models.Lead.id == models.EvalLabel.lead_id)
        .order_by(models.EvalLabel.lead_id)
    ).all()
    leads: list[EvalLead] = []
    for label, lead in rows:
        if label.expected_tier not in tiers or label.expected_signal not in keys:
            continue
        leads.append(
            EvalLead(
                id=f"lead-{lead.id}",
                company_name=lead.company_name,
                job_title=lead.job_title or lead.company_name,
                job_description=lead.raw_jd or "",
                company_domain=lead.company_domain,
                expected_tier=label.expected_tier,
                expected_signal=label.expected_signal,
            )
        )
    return leads
