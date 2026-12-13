"""``make cost``: LLM spend today, over the last 7 days and by feature, plus paid-API calls.

Reads the ``llm_usage`` and ``api_usage`` tables. Amounts are stored as integer micro-dollars and
only formatted as dollars here.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import db
import models
from services import llm
from services.pricing import format_usd

PLACES = 2


def _since_midnight_utc() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _spend(session: Session, since: datetime) -> int:
    query = select(func.coalesce(func.sum(models.LlmUsage.cost_micros), 0)).where(
        models.LlmUsage.created_at >= since
    )
    return int(session.execute(query).scalar_one())


def report(session: Session) -> str:
    today = _since_midnight_utc()
    week = today - timedelta(days=6)
    lines = [
        f"LLM spend today (UTC):      {format_usd(_spend(session, today), PLACES)}",
        f"LLM spend last 7 days:      {format_usd(_spend(session, week), PLACES)}",
        "",
        "By feature (last 7 days):",
    ]
    by_feature = session.execute(
        select(
            models.LlmUsage.feature,
            func.count(models.LlmUsage.id),
            func.sum(models.LlmUsage.cost_micros),
        )
        .where(models.LlmUsage.created_at >= week)
        .group_by(models.LlmUsage.feature)
        .order_by(func.sum(models.LlmUsage.cost_micros).desc())
    ).all()
    if not by_feature:
        lines.append("  (no LLM calls)")
    for feature, calls, cost in by_feature:
        lines.append(f"  {feature:<24} {calls:>5} calls  {format_usd(int(cost), PLACES)}")
    lines += ["", "Paid-API calls by provider (last 7 days):"]
    by_provider = session.execute(
        select(models.ApiUsage.provider, func.count(models.ApiUsage.id))
        .where(models.ApiUsage.created_at >= week)
        .group_by(models.ApiUsage.provider)
        .order_by(func.count(models.ApiUsage.id).desc())
    ).all()
    if not by_provider:
        lines.append("  (no paid-API calls)")
    for provider, calls in by_provider:
        lines.append(f"  {provider:<24} {calls:>5} calls")
    return "\n".join(lines)


def main() -> int:
    with db.SessionLocal() as session:
        print(report(session))
    llm.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
