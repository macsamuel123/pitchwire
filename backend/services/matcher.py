"""Match a lead to the consultancy's case studies (M10).

Ranking:
1. Case studies whose ``signal_match`` contains the lead's signal key come first.
2. Within each group, by cosine similarity between the lead's job-description embedding and the
   case study's embedding: computed by pgvector on PostgreSQL, in Python elsewhere.
3. Without embeddings on both sides, by tag overlap with the lead's tools, title and summary.

The top ``company.matching.top_n`` are stored in ``lead_case_study_matches`` (replacing earlier
matches) with an integer similarity in thousandths.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from services.pitch_generator import CaseStudyMatch


@dataclass(frozen=True)
class Match:
    capability: models.Capability
    rank: int
    similarity_milli: int
    signal_match: bool

    def for_prompt(self) -> CaseStudyMatch:
        cap = self.capability
        return CaseStudyMatch(
            title=cap.asset_name,
            summary=cap.description or "",
            outcome=cap.outcome or "",
            url=cap.url or "",
        )


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def _lead_text(lead: models.Lead) -> str:
    parts = [lead.job_title or "", lead.pain_point_summary or "", " ".join(lead.tech_stack or [])]
    return " ".join(parts).lower()


def _tag_overlap(lead: models.Lead, capability: models.Capability) -> float:
    tags = [str(t).lower() for t in capability.tech_tags or [] if str(t).strip()]
    if not tags:
        return 0.0
    text = _lead_text(lead)
    hits = sum(1 for tag in tags if re.search(rf"\b{re.escape(tag)}\b", text))
    return hits / len(tags)


def _similarities(
    db: Session, lead: models.Lead, capabilities: list[models.Capability]
) -> dict[int, float]:
    """Similarity per capability id: cosine where both sides have embeddings, else tags."""
    scores = {cap.id: _tag_overlap(lead, cap) for cap in capabilities}
    lead_vector: Any = lead.jd_embedding
    if lead_vector is None:
        return scores
    with_vectors = [cap for cap in capabilities if cap.vector_embedding is not None]
    if not with_vectors:
        return scores
    if db.get_bind().dialect.name == "postgresql":
        distance = models.Capability.vector_embedding.cosine_distance(lead_vector)
        rows = db.execute(
            select(models.Capability.id, (1 - distance).label("similarity")).where(
                models.Capability.id.in_([cap.id for cap in with_vectors])
            )
        ).all()
        scores.update({cap_id: float(sim) for cap_id, sim in rows})
    else:
        for cap in with_vectors:
            scores[cap.id] = _cosine(list(lead_vector), list(cap.vector_embedding))
    return scores


def rank(db: Session, lead: models.Lead) -> list[Match]:
    """The best case studies for ``lead``, without storing anything."""
    top_n = get_config().company.matching.top_n
    capabilities = list(
        db.execute(
            select(models.Capability).where(models.Capability.asset_type == "case_study")
        ).scalars()
    )
    if not capabilities:
        return []
    scores = _similarities(db, lead, capabilities)
    signal = lead.signal_category or ""

    def key(cap: models.Capability) -> tuple[bool, float, int]:
        matches_signal = signal in (cap.signal_match or [])
        return (not matches_signal, -scores[cap.id], cap.id)

    ordered = sorted(capabilities, key=key)[:top_n]
    return [
        Match(
            capability=cap,
            rank=i,
            similarity_milli=round(scores[cap.id] * 1000),
            signal_match=signal in (cap.signal_match or []),
        )
        for i, cap in enumerate(ordered, start=1)
    ]


def match(db: Session, lead: models.Lead) -> list[Match]:
    """Rank case studies for ``lead`` and store them, replacing any earlier matches."""
    matches = rank(db, lead)
    db.execute(
        delete(models.LeadCaseStudyMatch).where(models.LeadCaseStudyMatch.lead_id == lead.id)
    )
    now = datetime.now(timezone.utc)
    for m in matches:
        db.add(
            models.LeadCaseStudyMatch(
                lead_id=lead.id,
                capability_id=m.capability.id,
                rank=m.rank,
                similarity_milli=m.similarity_milli,
                created_at=now,
            )
        )
    db.commit()
    return matches


def stored(db: Session, lead_id: int) -> list[models.LeadCaseStudyMatch]:
    return list(
        db.execute(
            select(models.LeadCaseStudyMatch)
            .where(models.LeadCaseStudyMatch.lead_id == lead_id)
            .order_by(models.LeadCaseStudyMatch.rank)
        ).scalars()
    )
