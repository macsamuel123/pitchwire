"""Run scopes and spend caps.

Every LLM and paid-API call happens inside a run scope: one user action (``api:<endpoint>``)
or one scheduled job (``cron:<job>``). The scope creates a ``runs`` row with a fresh
``session_id``. Before each call the caps below are checked against what is already recorded:

| Cap                        | Default | Counts                                       |
|----------------------------|---------|----------------------------------------------|
| MAX_COST_PER_RUN_USD       | 2.00    | LLM spend in this run                        |
| MAX_COST_PER_DAY_USD       | 10.00   | LLM spend since 00:00 UTC                    |
| MAX_SEARCH_CALLS_PER_RUN   | 50      | job-board calls in this run                  |
| MAX_ENRICH_CALLS_PER_RUN   | 50      | enrichment calls in this run                 |
| MAX_PAID_API_CALLS_PER_DAY | 500     | non-free paid-API calls since 00:00 UTC      |

An unset or empty cap uses its default; it never means unlimited. When a cap trips, the run is
marked ``budget_exceeded``, the owner is alerted once per run, and ``BudgetExceeded`` is raised.
Nothing retries automatically.
"""

from __future__ import annotations

import functools
import inspect
import logging
import os
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, TypeVar

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import db
import models
from services import alerts

logger = logging.getLogger(__name__)

# Features that count toward the per-run job-board and enrichment caps.
SEARCH_FEATURE = "job_search"
ENRICH_FEATURE = "enrich"
# Posting approved content to an outside service (M28): counts toward the daily paid-API cap.
PUBLISH_FEATURE = "publish"
# Turning approved text into audio (M29): counts toward the daily paid-API cap.
MEDIA_FEATURE = "media"
# Providers that cost nothing per call. They are recorded but do not count toward the daily
# paid-API cap.
FREE_PROVIDERS = frozenset({"web", "duckduckgo"})

CAP_PER_RUN = "per_run"
CAP_PER_DAY = "per_day"
CAP_SEARCH_CALLS = "search_calls"
CAP_ENRICH_CALLS = "enrich_calls"
CAP_PAID_API_DAY = "paid_api_day"

_DEFAULT_USD = {"MAX_COST_PER_RUN_USD": "2.00", "MAX_COST_PER_DAY_USD": "10.00"}
_DEFAULT_CALLS = {
    "MAX_SEARCH_CALLS_PER_RUN": 50,
    "MAX_ENRICH_CALLS_PER_RUN": 50,
    "MAX_PAID_API_CALLS_PER_DAY": 500,
}


class BudgetExceeded(Exception):
    """A spend or call cap would be exceeded. Maps to HTTP 402."""

    def __init__(self, cap: str, spent: int, limit: int) -> None:
        super().__init__(f"{cap} cap reached: spent {spent} of {limit}")
        self.cap = cap
        self.spent = spent
        self.limit = limit


class NoRunScope(RuntimeError):
    """A paid call was made outside ``run_scope``, so no cap could be enforced."""


@dataclass
class RunState:
    run_id: int
    name: str
    session_id: str
    budget_exceeded: bool = False
    alerted: bool = False


_current_run: ContextVar[RunState | None] = ContextVar("pitchwire_run", default=None)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def today_start() -> datetime:
    now = utcnow()
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _session() -> Session:
    # Looked up on the module each time, so tests can point it at their own database.
    return db.SessionLocal()


# ── caps ──────────────────────────────────────────────────────────────────────


def usd_cap_micros(name: str) -> int:
    raw = os.environ.get(name, "").strip() or _DEFAULT_USD[name]
    try:
        value = Decimal(raw)
    except InvalidOperation:
        logger.error("%s=%r is not a number; using the default %s", name, raw, _DEFAULT_USD[name])
        value = Decimal(_DEFAULT_USD[name])
    return int(value * 1_000_000)


def call_cap(name: str) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return _DEFAULT_CALLS[name]
    try:
        return int(raw)
    except ValueError:
        logger.error("%s=%r is not a whole number; using the default", name, raw)
        return _DEFAULT_CALLS[name]


# ── run scope ─────────────────────────────────────────────────────────────────


def current_run() -> RunState:
    run = _current_run.get()
    if run is None:
        raise NoRunScope("paid calls must run inside budget.run_scope(...)")
    return run


def _set_status(run_id: int, status: str, finished: bool = False) -> None:
    with _session() as session:
        run = session.get(models.Run, run_id)
        if run is not None:
            run.status = status
            if finished:
                run.finished_at = utcnow()
            session.commit()


def create_run(name: str, status: str = "queued") -> int:
    """Create a run row now and return its id, for work that starts later in the background."""
    with _session() as session:
        run = models.Run(name=name, session_id=uuid.uuid4().hex, status=status, created_at=utcnow())
        session.add(run)
        session.commit()
        return run.id


@contextmanager
def run_scope(name: str, run_id: int | None = None) -> Iterator[RunState]:
    """Create a run with a fresh session_id (or resume ``run_id`` from ``create_run``); every
    paid call inside it is capped and recorded."""
    if run_id is None:
        run_id = create_run(name, status="running")
    with _session() as session:
        run = session.get(models.Run, run_id)
        if run is None:
            raise ValueError(f"run {run_id} does not exist")
        run.status = "running"
        session.commit()
        state = RunState(run_id=run.id, name=run.name, session_id=run.session_id)
    token = _current_run.set(state)
    try:
        yield state
    except BaseException:
        _set_status(state.run_id, "budget_exceeded" if state.budget_exceeded else "failed", True)
        raise
    else:
        _set_status(state.run_id, "budget_exceeded" if state.budget_exceeded else "completed", True)
    finally:
        _current_run.reset(token)


F = TypeVar("F", bound=Callable[..., Any])


def run_scoped(name: str) -> Callable[[F], F]:
    """Decorator: run a (sync or async) endpoint or job inside ``run_scope(name)``."""

    def decorate(fn: F) -> F:
        if inspect.iscoroutinefunction(fn):

            @functools.wraps(fn)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                with run_scope(name):
                    return await fn(*args, **kwargs)

            return async_wrapper  # type: ignore[return-value]

        @functools.wraps(fn)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            with run_scope(name):
                return fn(*args, **kwargs)

        return sync_wrapper  # type: ignore[return-value]

    return decorate


# ── tripping ──────────────────────────────────────────────────────────────────


def _trip(run: RunState, cap: str, spent: int, limit: int) -> BudgetExceeded:
    run.budget_exceeded = True
    _set_status(run.run_id, "budget_exceeded")
    if not run.alerted:
        run.alerted = True
        alerts.owner_alert(
            {
                "run_id": run.run_id,
                "run_name": run.name,
                "cap": cap,
                "spent_micros": spent,
                "limit_micros": limit,
            }
        )
    return BudgetExceeded(cap, spent, limit)


# ── LLM spend ─────────────────────────────────────────────────────────────────


def _llm_spend(
    session: Session, *, run_id: int | None = None, since: datetime | None = None
) -> int:
    query = select(func.coalesce(func.sum(models.LlmUsage.cost_micros), 0))
    if run_id is not None:
        query = query.where(models.LlmUsage.run_id == run_id)
    if since is not None:
        query = query.where(models.LlmUsage.created_at >= since)
    return int(session.execute(query).scalar_one())


def check_llm_budget(estimate_micros: int) -> RunState:
    """Raise ``BudgetExceeded`` if this call's worst-case cost would break a spend cap."""
    run = current_run()
    with _session() as session:
        run_spent = _llm_spend(session, run_id=run.run_id)
        day_spent = _llm_spend(session, since=today_start())
    run_cap = usd_cap_micros("MAX_COST_PER_RUN_USD")
    if run_spent + estimate_micros > run_cap:
        raise _trip(run, CAP_PER_RUN, run_spent, run_cap)
    day_cap = usd_cap_micros("MAX_COST_PER_DAY_USD")
    if day_spent + estimate_micros > day_cap:
        raise _trip(run, CAP_PER_DAY, day_spent, day_cap)
    return run


def record_llm_usage(
    run: RunState,
    *,
    feature: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cost: int,
    tier: str | None = None,
    route_reason: str | None = None,
) -> None:
    with _session() as session:
        session.add(
            models.LlmUsage(
                run_id=run.run_id,
                feature=feature,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_micros=cost,
                created_at=utcnow(),
                tier=tier,
                route_reason=route_reason,
            )
        )
        session.commit()


# ── paid-API calls ────────────────────────────────────────────────────────────


def _api_calls(
    session: Session,
    *,
    run_id: int | None = None,
    feature: str | None = None,
    since: datetime | None = None,
    paid_only: bool = False,
) -> int:
    query = select(func.count(models.ApiUsage.id))
    if run_id is not None:
        query = query.where(models.ApiUsage.run_id == run_id)
    if feature is not None:
        query = query.where(models.ApiUsage.feature == feature)
    if since is not None:
        query = query.where(models.ApiUsage.created_at >= since)
    if paid_only:
        query = query.where(models.ApiUsage.provider.not_in(FREE_PROVIDERS))
    return int(session.execute(query).scalar_one())


def check_and_record_api_call(provider: str, feature: str) -> RunState:
    """Enforce the call caps for one HTTP call, then record it in ``api_usage``."""
    run = current_run()
    with _session() as session:
        if feature == SEARCH_FEATURE:
            used = _api_calls(session, run_id=run.run_id, feature=SEARCH_FEATURE)
            limit = call_cap("MAX_SEARCH_CALLS_PER_RUN")
            if used >= limit:
                raise _trip(run, CAP_SEARCH_CALLS, used, limit)
        if feature == ENRICH_FEATURE:
            used = _api_calls(session, run_id=run.run_id, feature=ENRICH_FEATURE)
            limit = call_cap("MAX_ENRICH_CALLS_PER_RUN")
            if used >= limit:
                raise _trip(run, CAP_ENRICH_CALLS, used, limit)
        if provider not in FREE_PROVIDERS:
            used = _api_calls(session, since=today_start(), paid_only=True)
            limit = call_cap("MAX_PAID_API_CALLS_PER_DAY")
            if used >= limit:
                raise _trip(run, CAP_PAID_API_DAY, used, limit)
        session.add(
            models.ApiUsage(
                run_id=run.run_id, provider=provider, feature=feature, created_at=utcnow()
            )
        )
        session.commit()
    return run
