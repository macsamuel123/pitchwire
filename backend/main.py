import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from routers import assessments, capabilities, contacts, leads, media, noise_gate, outreach, scraper
from services import job_searcher

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _flag(name: str) -> bool:
    """Read a boolean feature flag. Anything other than "true" (case-insensitive) is off."""
    return os.environ.get(name, "false").strip().lower() == "true"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Nothing that costs money or calls the network runs at import or startup unless asked to.
    scheduler = AsyncIOScheduler()
    app.state.scheduler = scheduler
    if _flag("SCHEDULER_ENABLED"):
        scheduler.add_job(
            job_searcher.run_search_cycle,
            "interval",
            hours=6,
            id="job_search",
            replace_existing=True,
        )
        scheduler.start()
        logger.info("APScheduler started: job search runs every 6 hours")
    if _flag("SEARCH_ON_STARTUP"):
        asyncio.create_task(job_searcher.run_search_cycle())
    try:
        yield
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)


app = FastAPI(
    lifespan=lifespan,
    title="SignalHunter API",
    description="Microsoft-stack SMB lead intelligence and pitch management.",
    version="0.2.0",
)

_extra_origins = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip()]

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
app.include_router(assessments.router)
app.include_router(contacts.router)
app.include_router(media.router)
app.include_router(scraper.router)
app.include_router(noise_gate.router)

static_dir = Path(__file__).parent / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/health", tags=["meta"])
def health_check():
    return {"status": "ok", "service": "SignalHunter API", "version": "0.2.0"}
