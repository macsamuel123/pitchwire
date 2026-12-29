import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from dotenv import load_dotenv

load_dotenv()

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

import auth
import runtime
import tenancy
from consultancy.loader import get_config
from routers import (
    admin as admin_router,
)
from routers import (
    capabilities,
    config_public,
    contacts,
    leads,
    media,
    noise_gate,
    outreach,
    scraper,
    spend,
    static_files,
    suppressions,
)
from routers import (
    connections as connections_router,
)
from routers import (
    content as content_router,
)
from routers import (
    content_chat as content_chat_router,
)
from routers import (
    guard as guard_router,
)
from routers import (
    hooks as hooks_router,
)
from routers import (
    linkedin_dm as linkedin_dm_router,
)
from routers import (
    overview as overview_router,
)
from routers import (
    settings as settings_router,
)
from routers import (
    signals as signals_router,
)
from services import (
    budget,
    buying_signals,
    compliance,
    content,
    credentials,
    followups,
    inbox,
    job_searcher,
    llm,
    providers,
    replies,
    workspace,
)
from services.errors import IllegalTransition, ProviderError, UnsafeInput
from tenancy import WorkspaceMiddleware

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _flag(name: str) -> bool:
    """Read a boolean feature flag. Anything other than "true" (case-insensitive) is off."""
    return os.environ.get(name, "false").strip().lower() == "true"


async def _scheduled_search_once(name: str = "cron:job_search") -> None:
    """One scheduled search cycle in its own run scope, so its spend is capped and traced."""
    try:
        with budget.run_scope(name):
            await job_searcher.run_search_cycle()
    except budget.BudgetExceeded as exc:
        logger.error("Scheduled search stopped: %s", exc)
    finally:
        llm.flush()


async def _scheduled_signals_once(name: str = "cron:signals") -> None:
    """One check of the buying-signal sources (M49), in its own capped run."""
    try:
        with budget.run_scope(name):
            await buying_signals.run_cycle()
    except budget.BudgetExceeded as exc:
        logger.error("Scheduled signal check stopped: %s", exc)
    finally:
        llm.flush()


async def _scheduled_followups_once(name: str = "cron:followups") -> None:
    """Draft the follow-ups that came due (M21-C6), in their own capped run."""
    import db as app_db

    db = app_db.SessionLocal()
    try:
        with budget.run_scope(name):
            result = await followups.run(db)
        logger.info("Follow-ups: %s", result.as_dict())
    except budget.BudgetExceeded as exc:
        logger.error("Scheduled follow-ups stopped: %s", exc)
    finally:
        db.close()
        llm.flush()


async def _scheduled_inbox_once(name: str = "cron:inbox") -> None:
    """Read new replies (M22-C5), in their own capped run."""
    import db as app_db

    if not inbox.configured():
        return
    db = app_db.SessionLocal()
    try:
        with budget.run_scope(name):
            result = replies.poll(db)
        logger.info("Inbox: %s", result.as_dict())
    except budget.BudgetExceeded as exc:
        logger.error("Scheduled inbox poll stopped: %s", exc)
    except OSError:
        logger.exception("Scheduled inbox poll could not read the mailbox")
    finally:
        db.close()
        llm.flush()


async def _scheduled_content_once(name: str = "cron:content") -> None:
    """Draft the next blog post when one is due (M24-C6), in its own capped run."""
    import db as app_db

    if not content.settings().enabled:
        return
    db = app_db.SessionLocal()
    try:
        with budget.run_scope(name):
            post = content.run(db)
        logger.info("Content: %s", f"drafted post {post.id}" if post else "nothing due")
    except budget.BudgetExceeded as exc:
        logger.error("Scheduled content draft stopped: %s", exc)
    except ProviderError:
        logger.exception("Scheduled content draft failed")
    finally:
        db.close()
        llm.flush()


async def _scheduled_web_leads_once(name: str = "cron:web_leads") -> None:
    """The weekly web search lanes (M60), in their own capped run, when turned on."""
    from services import web_leads

    if not get_config().signals.web_search.enabled:
        return
    try:
        with budget.run_scope(name):
            await web_leads.run()
    except web_leads.LaneError as exc:
        logger.warning("Scheduled web search lanes skipped: %s", exc)
    except budget.BudgetExceeded as exc:
        logger.error("Scheduled web search lanes stopped: %s", exc)
    finally:
        llm.flush()


def active_workspaces() -> list[int]:
    """Workspaces the scheduler works for (M41): workspace 1 always (self-hosting), and every
    other workspace once its setup wizard is finished."""
    from sqlalchemy import select

    import db as app_db
    import models

    with app_db.SessionLocal() as session:
        finished = session.execute(
            select(models.WorkspaceSetting.workspace_id)
            .where(models.WorkspaceSetting.section == "setup")
            .execution_options(all_workspaces=True)
        ).scalars()
        ids = {tenancy.DEFAULT_WORKSPACE} | {
            ws for ws in finished if workspace.setup_row_complete(session, ws)
        }
    return sorted(ids)


async def _for_each_workspace(job: Any, name: str) -> None:
    """Run one scheduled job for every active workspace, each on its own keys, settings and
    spending caps. One workspace's failure is logged and never stops the others."""
    for workspace_id in active_workspaces():
        with tenancy.use(workspace_id):
            try:
                await job(name)
            except Exception:
                logger.exception("Scheduled %s failed for workspace %s", name, workspace_id)


async def scheduled_search(name: str = "cron:job_search") -> None:
    await _for_each_workspace(_scheduled_search_once, name)


async def scheduled_signals(name: str = "cron:signals") -> None:
    await _for_each_workspace(_scheduled_signals_once, name)


async def scheduled_followups(name: str = "cron:followups") -> None:
    await _for_each_workspace(_scheduled_followups_once, name)


async def scheduled_inbox(name: str = "cron:inbox") -> None:
    await _for_each_workspace(_scheduled_inbox_once, name)


async def scheduled_content(name: str = "cron:content") -> None:
    await _for_each_workspace(_scheduled_content_once, name)


async def scheduled_web_leads(name: str = "cron:web_leads") -> None:
    await _for_each_workspace(_scheduled_web_leads_once, name)


def _mark_interrupted_runs() -> None:
    """A search run still queued or running at startup died with the last server (M14-C9)."""
    from sqlalchemy import select

    import db as app_db
    import models

    try:
        with app_db.SessionLocal() as session:
            workspace_ids = [tenancy.DEFAULT_WORKSPACE]
            try:
                workspace_ids = (
                    list(session.execute(select(models.Workspace.id)).scalars()) or workspace_ids
                )
            except SQLAlchemyError:
                session.rollback()
        for workspace_id in workspace_ids:
            with tenancy.use(workspace_id), app_db.SessionLocal() as session:
                job_searcher.mark_interrupted_runs(session)
    except SQLAlchemyError as exc:  # e.g. a database that isn't migrated yet
        logger.error("Could not check for interrupted runs: %s", exc)


def _apply_saved_settings() -> None:
    import db as app_db
    from consultancy import loader

    # Each workspace's saved settings load on its first request (M40); workspace 1's are
    # checked here so a problem stops startup with a clear message.
    loader.set_provider(workspace.overrides_for)

    session = app_db.SessionLocal()
    try:
        workspace.apply_saved(session)
    finally:
        session.close()


def _load_credentials() -> None:
    import db as app_db

    session = app_db.SessionLocal()
    try:
        credentials.load(session)
    finally:
        session.close()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Nothing that costs money or calls the network runs at import or startup unless asked to.
    runtime.check_startup()
    auth.check_token_config()
    _apply_saved_settings()  # settings saved in the dashboard (M33), laid over the config files
    _load_credentials()  # keys and mailbox saved in Settings → Connections (M38)
    config = get_config()  # fail fast on a missing or invalid consultancy config
    logger.info("Consultancy config loaded: %s (%s)", config.company.name, config.path)
    _mark_interrupted_runs()
    llm.tracing_status()
    scheduler = AsyncIOScheduler()
    app.state.scheduler = scheduler
    if _flag("SCHEDULER_ENABLED"):
        scheduler.add_job(
            scheduled_search,
            "interval",
            hours=6,
            id="job_search",
            replace_existing=True,
        )
        scheduler.add_job(
            scheduled_signals,
            "interval",
            hours=12,
            id="signals",
            replace_existing=True,
        )
        scheduler.add_job(
            scheduled_followups,
            "interval",
            hours=1,
            id="followups",
            replace_existing=True,
        )
        scheduler.add_job(
            scheduled_inbox,
            "interval",
            minutes=15,
            id="inbox",
            replace_existing=True,
        )
        scheduler.add_job(
            scheduled_content,
            "interval",
            hours=6,
            id="content",
            replace_existing=True,
        )
        web = config.signals.web_search  # weekly, on the day and hour in signals.yaml (M60)
        scheduler.add_job(
            scheduled_web_leads,
            "cron",
            day_of_week=web.day_of_week,
            hour=web.hour_utc,
            minute=7,
            timezone="UTC",
            id="web_leads",
            replace_existing=True,
        )
        scheduler.start()
        logger.info(
            "APScheduler started: job search every 6 hours, signals every 12, follow-ups"
            " hourly, inbox every 15 min, content check every 6 hours, web search lanes weekly"
            " when turned on"
        )
    if _flag("SEARCH_ON_STARTUP"):
        asyncio.create_task(scheduled_search("cron:startup_search"))
    try:
        yield
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)
        llm.flush()


class UTF8JSONResponse(JSONResponse):
    """JSON with an explicit charset, so clients like Windows PowerShell decode "—" correctly."""

    media_type = "application/json; charset=utf-8"


app = FastAPI(
    lifespan=lifespan,
    default_response_class=UTF8JSONResponse,
    # Every route requires the API token except GET /health, GET /unsubscribe (auth.EXEMPT) and
    # the inbound webhooks under /hooks/, which carry their own secret (auth.HOOK_PREFIXES).
    dependencies=[Depends(auth.require_token)],
    title="Pitchwire API",
    description="Lead intelligence and pitch drafting for consultancies.",
    version="0.2.0",
)


@app.exception_handler(budget.BudgetExceeded)
async def _budget_exceeded(request: Request, exc: budget.BudgetExceeded) -> JSONResponse:
    return JSONResponse(
        status_code=402,
        content={
            "detail": "Budget cap reached",
            "cap": exc.cap,
            "spent": exc.spent,
            "limit": exc.limit,
        },
    )


@app.exception_handler(UnsafeInput)
async def _unsafe_input(request: Request, exc: UnsafeInput) -> JSONResponse:
    """The security screen held untrusted text (M55): a person reviews it on the Spend page."""
    return JSONResponse(
        status_code=409,
        content={"detail": str(exc), "guard_event_id": exc.event_id, "reasons": exc.reasons},
    )


@app.exception_handler(ProviderError)
async def _provider_error(request: Request, exc: ProviderError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.exception_handler(compliance.ComplianceFailed)
async def _compliance_failed(request: Request, exc: compliance.ComplianceFailed) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "detail": "Send blocked by the compliance gate",
            "failed": [r.as_dict() for r in exc.failed],
        },
    )


@app.exception_handler(providers.ProviderNotAllowed)
async def _provider_not_allowed(
    request: Request, exc: providers.ProviderNotAllowed
) -> JSONResponse:
    return JSONResponse(status_code=403, content={"detail": str(exc)})


@app.exception_handler(IllegalTransition)
async def _illegal_transition(request: Request, exc: IllegalTransition) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(exc)})


_extra_origins = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip()]

# The workspace for each request (M39), from the X-Workspace-Id header the proxy sends.
app.add_middleware(WorkspaceMiddleware)  # type: ignore[arg-type]
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:3001",
        "http://localhost:3002",
        "http://localhost:3003",
        "http://localhost:8001",
        *_extra_origins,
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(leads.router)
app.include_router(capabilities.router)
app.include_router(outreach.router)
app.include_router(contacts.router)
app.include_router(media.router)
app.include_router(scraper.router)
app.include_router(noise_gate.router)
app.include_router(noise_gate.log_router)
app.include_router(suppressions.router)
app.include_router(suppressions.unsubscribe_router)
app.include_router(spend.router)
app.include_router(signals_router.router)
app.include_router(linkedin_dm_router.router)
app.include_router(hooks_router.router)
app.include_router(guard_router.router)
app.include_router(content_chat_router.router)
app.include_router(content_router.router)
app.include_router(overview_router.router)
app.include_router(settings_router.router)
app.include_router(connections_router.router)
app.include_router(admin_router.router)
app.include_router(config_public.router)
app.include_router(static_files.router)


@app.get("/health", tags=["meta"])
def health_check():
    return {"status": "ok", "service": "Pitchwire API", "version": "0.2.0"}
