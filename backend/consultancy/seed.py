"""``make seed``: load the active config's case studies into the capabilities table (M10).

Upserts each case study by ``external_id`` (its id in case_studies.json), so running it twice
changes nothing. Rows seeded from another config (an ``external_id`` the active config does not
have) are removed. Capabilities added in the UI have no ``external_id`` and are left alone.

Embeddings use ``text-embedding-3-small`` through ``services/llm.py`` (feature
``seed_embeddings``) only when ``OPENAI_API_KEY`` is set or ``FAKE_PROVIDERS=true``; otherwise
rows are seeded without embeddings and matching falls back to tag overlap.
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

import db
import models
import runtime
from consultancy.loader import get_config
from consultancy.schema import CaseStudy
from services import budget, llm

logger = logging.getLogger(__name__)

EMBED_FEATURE = "seed_embeddings"


@dataclass(frozen=True)
class SeedResult:
    created: int
    updated: int
    removed: int
    embedded: int


def embeddings_enabled() -> bool:
    """Embeddings need the provider on the allow-list and a key (or the fakes).

    The key is read through ``credentials.get`` like everywhere else, so a value saved in the
    dashboard (Settings → Connections) counts, not only the ``OPENAI_API_KEY`` env var.
    """
    from services import credentials, llm

    if not llm.embeddings_allowed():
        return False
    return runtime.fake_providers() or bool(credentials.get("OPENAI_API_KEY").strip())


def embedding_text(study: CaseStudy) -> str:
    """The text a case study is embedded from: everything a lead might match against."""
    parts = [study.title, study.industry, study.challenge, study.solution, study.outcome]
    if study.tags:
        parts.append("Tags: " + ", ".join(study.tags))
    return "\n".join(parts)


def _apply(row: models.Capability, study: CaseStudy) -> None:
    row.external_id = study.id
    row.asset_name = study.title
    row.description = f"{study.challenge} {study.solution}"
    row.outcome = study.outcome
    row.tech_tags = list(study.tags)
    row.asset_type = "case_study"
    row.url = study.url
    row.client_industry = study.industry
    row.signal_match = list(study.signal_match)


def seed(session: Session) -> SeedResult:
    """Upsert the active config's case studies. Embedding calls need a run scope."""
    studies = get_config().case_studies
    wanted = {s.id for s in studies}

    # Embed before writing anything: usage rows are recorded in their own transaction, and
    # SQLite allows only one writer at a time.
    vectors: list[list[float]] | None = None
    if not studies:
        pass
    elif embeddings_enabled():
        vectors = llm.embed_batch(EMBED_FEATURE, [embedding_text(study) for study in studies])
    else:
        logger.info(
            "Seeded case studies without embeddings: set OPENAI_API_KEY to enable them "
            "(matching falls back to tag overlap)"
        )

    existing = {
        row.external_id: row
        for row in session.execute(
            select(models.Capability).where(models.Capability.external_id.is_not(None))
        ).scalars()
    }

    stale = [ext for ext in existing if ext not in wanted]
    if stale:
        stale_ids = [existing[ext].id for ext in stale]
        session.execute(
            delete(models.LeadCaseStudyMatch).where(
                models.LeadCaseStudyMatch.capability_id.in_(stale_ids)
            )
        )
        session.execute(delete(models.Capability).where(models.Capability.id.in_(stale_ids)))

    created = updated = 0
    rows: list[tuple[models.Capability, CaseStudy]] = []
    for study in studies:
        row = existing.get(study.id)
        if row is None:
            row = models.Capability()
            session.add(row)
            created += 1
        else:
            updated += 1
        _apply(row, study)
        rows.append((row, study))

    embedded = 0
    if vectors is not None:
        for (row, _), vector in zip(rows, vectors, strict=True):
            row.vector_embedding = vector
        embedded = len(vectors)

    session.commit()
    return SeedResult(created=created, updated=updated, removed=len(stale), embedded=embedded)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        with budget.run_scope("cli:seed"), db.SessionLocal() as session:
            result = seed(session)
    finally:
        llm.flush()
    print(
        f"[seed] {result.created} created, {result.updated} updated, {result.removed} removed, "
        f"{result.embedded} embedded"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
