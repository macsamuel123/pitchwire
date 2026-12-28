"""Score leads with a scoring pack from scoring.yaml (M11).

One LLM call (feature ``scoring``) rates every dimension against its rubric. Scores are clamped
to the pack's scale, and the total is ``round(100 * sum(weight * (score - min) / (max - min)))``.
The result is stored in ``lead_scores`` and the ``scoring`` stage in ``lead_stages`` is set to
``done``. A malformed reply stores no score and sets the stage to ``failed`` with the reason;
it never raises to the caller. A tripped budget cap is recorded and then re-raised.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from consultancy.schema import Pack
from services import budget, llm, prompts
from services.errors import ProviderError
from services.pitch_generator import LeadContext, template_variables

logger = logging.getLogger(__name__)

STAGE = "scoring"
SCORING_MAX_TOKENS = 400
JOB_DESCRIPTION_CHARS = 4000


class ScoringError(ValueError):
    """The model's reply could not be turned into a score."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def set_stage(db: Session, lead_id: int, stage: str, status: str, error: str | None = None) -> None:
    row = db.execute(
        select(models.LeadStage).where(
            models.LeadStage.lead_id == lead_id, models.LeadStage.stage == stage
        )
    ).scalar_one_or_none()
    if row is None:
        row = models.LeadStage(lead_id=lead_id, stage=stage)
        db.add(row)
    row.status = status
    row.error = error
    row.updated_at = _now()
    db.commit()


def build_prompt(lead: models.Lead, pack: Pack, template: str = "scoring.j2") -> str:
    variables = template_variables(LeadContext.from_lead(lead), [])
    variables["job"]["description"] = (lead.raw_jd or "")[:JOB_DESCRIPTION_CHARS]
    rubrics = [
        {
            "key": d.key,
            "label": d.label,
            "rubric": prompts.render_config_template(d.rubric, dimension=d, **variables),
        }
        for d in pack.dimensions
    ]
    return prompts.render(template, pack=pack, rubrics=rubrics, **variables)


def parse_reply(raw: str, pack: Pack) -> dict[str, int]:
    """The dimension scores in ``raw``, clamped to the scale. Raises ScoringError."""
    start, end = raw.find("{"), raw.rfind("}") + 1
    if start < 0 or end <= start:
        raise ScoringError("reply contains no JSON object")
    try:
        data: Any = json.loads(raw[start:end])
    except json.JSONDecodeError as exc:
        raise ScoringError(f"reply is not valid JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ScoringError("reply is not a JSON object")

    low, high = pack.scale.min, pack.scale.max
    scores: dict[str, int] = {}
    for dimension in pack.dimensions:
        value = data.get(dimension.key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ScoringError(f"missing or non-numeric score for {dimension.key!r}")
        scores[dimension.key] = min(high, max(low, round(value)))
    return scores


def total_for(scores: dict[str, int], pack: Pack) -> int:
    low, high = pack.scale.min, pack.scale.max
    weighted = sum(d.weight * (scores[d.key] - low) / (high - low) for d in pack.dimensions)
    return round(100 * weighted)


def tier_for(total: int, pack: Pack) -> str:
    reached = [t for t in pack.tiers if total >= t.min_total]
    best = (
        max(reached, key=lambda t: t.min_total)
        if reached
        else min(pack.tiers, key=lambda t: t.min_total)
    )
    return best.label


def score(db: Session, lead: models.Lead, pack: Pack | None = None) -> models.LeadScore | None:
    """Score ``lead`` with ``pack`` (default: the active pack). Needs a run scope."""
    pack = pack or get_config().scoring.active()
    prompt = build_prompt(lead, pack)
    try:
        raw = llm.complete(
            "scoring",
            prompt,
            max_tokens=SCORING_MAX_TOKENS,
            tier="fast",
            untrusted=(lead.job_title or "", lead.raw_jd or ""),
        )
        scores = parse_reply(raw, pack)
    except budget.BudgetExceeded as exc:
        set_stage(db, lead.id, STAGE, "failed", f"budget cap reached: {exc.cap}")
        raise
    except (ScoringError, ProviderError) as exc:
        logger.warning("Scoring failed for lead %s: %s", lead.id, exc)
        set_stage(db, lead.id, STAGE, "failed", str(exc))
        return None

    total = total_for(scores, pack)
    row = db.execute(
        select(models.LeadScore).where(
            models.LeadScore.lead_id == lead.id, models.LeadScore.pack_id == pack.id
        )
    ).scalar_one_or_none()
    if row is None:
        row = models.LeadScore(lead_id=lead.id, pack_id=pack.id)
        db.add(row)
    row.dimension_scores = scores
    row.total = total
    row.tier = tier_for(total, pack)
    row.scored_at = _now()
    db.commit()
    set_stage(db, lead.id, STAGE, "done")
    return row


def latest(db: Session, lead_id: int) -> models.LeadScore | None:
    """The lead's score under the active pack, if it has one."""
    return db.execute(
        select(models.LeadScore).where(
            models.LeadScore.lead_id == lead_id,
            models.LeadScore.pack_id == get_config().scoring.active_pack,
        )
    ).scalar_one_or_none()


def describe(row: models.LeadScore) -> dict[str, Any]:
    """The API shape: labels and gap recommendations come from the pack in config."""
    packs = {p.id: p for p in get_config().scoring.packs}
    pack = packs.get(row.pack_id)
    labels = {d.key: d.label for d in pack.dimensions} if pack else {}
    order = [d.key for d in pack.dimensions] if pack else list(row.dimension_scores)
    scores = row.dimension_scores
    gaps = []
    if pack:
        gaps = [
            {"key": key, "recommendation": pack.gap_recommendations[key]}
            for key in order
            if key in scores
            and scores[key] < pack.gap_threshold
            and key in pack.gap_recommendations
        ]
    return {
        "pack_id": row.pack_id,
        "pack_name": pack.name if pack else row.pack_id,
        "dimensions": [
            {"key": key, "label": labels.get(key, key), "score": scores[key]}
            for key in order
            if key in scores
        ],
        "total": row.total,
        "tier": row.tier,
        "gaps": gaps,
    }
