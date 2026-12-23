"""Spend summary for the dashboard: integer micro-dollars throughout (M5)."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from typing_extensions import TypedDict  # Pydantic needs this TypedDict on Python < 3.12

import models
from services import budget


class FeatureSpend(TypedDict):
    feature: str
    micros: int


class ProviderCalls(TypedDict):
    provider: str
    count: int


class RouteSpend(TypedDict):
    tier: str
    reason: str
    calls: int
    micros: int


class Caps(TypedDict):
    per_run_micros: int
    per_day_micros: int


class SpendSummary(TypedDict):
    today_micros: int
    week_micros: int
    by_feature: list[FeatureSpend]
    caps: Caps
    remaining_today_micros: int
    paid_api_calls_today: list[ProviderCalls]
    by_route: list[RouteSpend]


def _llm_since(session: Session, since: object) -> int:
    query = select(func.coalesce(func.sum(models.LlmUsage.cost_micros), 0)).where(
        models.LlmUsage.created_at >= since
    )
    return int(session.execute(query).scalar_one())


def summary(session: Session) -> SpendSummary:
    """Today is since 00:00 UTC; the week is today plus the six days before it."""
    today = budget.today_start()
    week = today - timedelta(days=6)
    today_micros = _llm_since(session, today)
    by_feature = session.execute(
        select(models.LlmUsage.feature, func.sum(models.LlmUsage.cost_micros))
        .where(models.LlmUsage.created_at >= week)
        .group_by(models.LlmUsage.feature)
        .order_by(func.sum(models.LlmUsage.cost_micros).desc(), models.LlmUsage.feature)
    ).all()
    calls = session.execute(
        select(models.ApiUsage.provider, func.count(models.ApiUsage.id))
        .where(models.ApiUsage.created_at >= today)
        .group_by(models.ApiUsage.provider)
        .order_by(func.count(models.ApiUsage.id).desc(), models.ApiUsage.provider)
    ).all()
    routes = session.execute(
        select(
            models.LlmUsage.tier,
            models.LlmUsage.route_reason,
            func.count(models.LlmUsage.id),
            func.sum(models.LlmUsage.cost_micros),
        )
        .where(models.LlmUsage.created_at >= week, models.LlmUsage.tier.is_not(None))
        .group_by(models.LlmUsage.tier, models.LlmUsage.route_reason)
        .order_by(func.sum(models.LlmUsage.cost_micros).desc())
    ).all()
    per_day = budget.usd_cap_micros("MAX_COST_PER_DAY_USD")
    return {
        "today_micros": today_micros,
        "week_micros": _llm_since(session, week),
        "by_feature": [{"feature": f, "micros": int(m)} for f, m in by_feature],
        "caps": {
            "per_run_micros": budget.usd_cap_micros("MAX_COST_PER_RUN_USD"),
            "per_day_micros": per_day,
        },
        "remaining_today_micros": max(0, per_day - today_micros),
        "paid_api_calls_today": [{"provider": p, "count": int(c)} for p, c in calls],
        "by_route": [
            {"tier": t, "reason": r or "", "calls": int(n), "micros": int(m or 0)}
            for t, r, n, m in routes
        ],
    }
