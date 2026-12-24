"""Shared test setup.

Pytest needs no environment variables beyond the ones set here. This module runs before any
app module is imported, so the app's engine points at an empty, never-migrated SQLite file and
every flag that would start background work is off.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
_TMP_DIR = Path(tempfile.mkdtemp(prefix="pitchwire-tests-"))
UNMIGRATED_DB_PATH = _TMP_DIR / "app_unmigrated.db"

# Set before importing the app: load_dotenv() never overrides variables that already exist.
os.environ["DATABASE_URL"] = f"sqlite:///{UNMIGRATED_DB_PATH}"
os.environ["ENVIRONMENT"] = "test"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["SEARCH_ON_STARTUP"] = "false"
# Every provider is faked (INV-12), and nothing is traced or alerted unless a test opts in.
os.environ["FAKE_PROVIDERS"] = "true"
# Every test runs against the Harborline demo config unless it uses config_override (M6).
REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_CONFIG = REPO_ROOT / "config.demo"
FIXTURE_CONFIGS = Path(__file__).resolve().parent / "fixtures" / "configs"
os.environ["CONSULTANCY_CONFIG"] = str(DEMO_CONFIG)
# The shared bearer token the backend requires (M4). The client fixture sends it.
TEST_API_TOKEN = "test-token-0123456789abcdef0123456789"
os.environ["API_TOKEN"] = TEST_API_TOKEN
for _name in (
    "LANGFUSE_PUBLIC_KEY",
    "LANGFUSE_SECRET_KEY",
    "OWNER_ALERT_WEBHOOK_URL",
    "LLM_MODEL_DEFAULT",
    "LLM_MODEL_FAST",
    "MAX_COST_PER_RUN_USD",
    "MAX_COST_PER_DAY_USD",
    "MAX_SEARCH_CALLS_PER_RUN",
    "MAX_ENRICH_CALLS_PER_RUN",
    "MAX_PAID_API_CALLS_PER_DAY",
):
    os.environ.pop(_name, None)

LOCALHOST = ["127.0.0.1", "localhost", "::1"]


def alembic_config(url: str):  # type: ignore[no-untyped-def]
    """An Alembic config for this repo that targets ``url``, independent of the cwd."""
    from alembic.config import Config

    cfg = Config(str(BACKEND_DIR / "alembic" / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("prepend_sys_path", str(BACKEND_DIR))
    cfg.attributes["sqlalchemy.url"] = url
    return cfg


def migrate(url: str, revision: str = "head") -> None:
    from alembic import command

    command.upgrade(alembic_config(url), revision)


def downgrade(url: str, revision: str = "base") -> None:
    from alembic import command

    command.downgrade(alembic_config(url), revision)


@pytest.fixture(autouse=True)
def _decks_in_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Generated decks go to a temp folder, never into the repo."""
    from services import deck_generator

    monkeypatch.setattr(deck_generator, "STATIC_DIR", tmp_path / "decks")


@pytest.fixture(autouse=True)
def _isolated_providers() -> Iterator[None]:
    """Each test starts with no tracing client and empty fake call logs."""
    from fakes.http import fake_calls
    from fakes.inbox import fake_inbox
    from fakes.llm import fake_embeddings, fake_llm
    from fakes.smtp import fake_smtp
    from services import llm

    llm.set_langfuse_client(None)
    fake_llm.calls.clear()
    fake_llm.overrides.clear()
    fake_llm.scripts.clear()
    fake_embeddings.calls.clear()
    fake_calls.clear()
    fake_smtp.sent.clear()
    fake_smtp.fail_with = None
    fake_inbox.clear()
    yield
    llm.reset_langfuse_client()


@pytest.fixture
def config():  # type: ignore[no-untyped-def]
    """The loaded demo consultancy config."""
    from consultancy.loader import get_config

    return get_config()


@pytest.fixture
def config_override(monkeypatch: pytest.MonkeyPatch) -> Iterator:  # type: ignore[type-arg]
    """Call with a fixture name to load backend/tests/fixtures/configs/<name> instead.

    The cache is reset before and after, so later tests see the demo config again.
    """
    from consultancy import loader

    def use(name: str):  # type: ignore[no-untyped-def]
        monkeypatch.setenv("CONSULTANCY_CONFIG", str(FIXTURE_CONFIGS / name))
        loader.reset_cache()
        return loader.get_config()

    yield use
    loader.reset_cache()


_TEMPLATE_DB = _TMP_DIR / "migrated_template.db"


def _migrated_template() -> Path:
    """A SQLite file migrated to head once per test session; each test gets a copy, which is
    much faster than running every migration per test."""
    if not _TEMPLATE_DB.exists():
        migrate(f"sqlite:///{_TEMPLATE_DB}")
    return _TEMPLATE_DB


@pytest.fixture
def db_engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    """A fresh SQLite database, migrated with ``alembic upgrade head``, one per test.

    ``db.SessionLocal`` points at it too, so code that opens its own sessions (run scopes,
    usage rows) writes here.
    """
    import db as app_db

    target = tmp_path / "test.db"
    shutil.copyfile(_migrated_template(), target)
    url = f"sqlite:///{target}"
    engine = create_engine(url)
    monkeypatch.setattr(app_db, "SessionLocal", sessionmaker(bind=engine, autoflush=False))
    yield engine
    engine.dispose()


@pytest.fixture
def db(db_engine: Engine) -> Iterator[Session]:
    session = sessionmaker(bind=db_engine, autoflush=False)()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(db_engine: Engine) -> Iterator:  # type: ignore[type-arg]
    """A FastAPI TestClient whose requests use the per-test ``db`` database."""
    from fastapi.testclient import TestClient

    from db import get_db
    from main import app

    sessions = sessionmaker(bind=db_engine, autoflush=False)

    def _get_test_db() -> Iterator[Session]:
        session = sessions()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _get_test_db
    try:
        with TestClient(app, headers={"Authorization": f"Bearer {TEST_API_TOKEN}"}) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def _postgres_url_or_skip() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        return url
    message = "TEST_DATABASE_URL is not set"
    if os.environ.get("REQUIRE_POSTGRES_TESTS") == "1":
        pytest.fail(f"{message}, and REQUIRE_POSTGRES_TESTS=1 forbids skipping postgres tests")
    pytest.skip(message)


def pytest_runtest_setup(item: pytest.Item) -> None:
    # Skip (or fail, in CI) every postgres-marked test when there is no database, even one
    # that forgets to request the fixture.
    if item.get_closest_marker("postgres") is not None:
        _postgres_url_or_skip()


@pytest.fixture
def postgres(request: pytest.FixtureRequest) -> Iterator[Engine]:
    """A migrated PostgreSQL+pgvector database at TEST_DATABASE_URL. Its tables are dropped.

    Only for tests marked ``@pytest.mark.postgres``. Sockets are re-enabled for localhost only.
    """
    if request.node.get_closest_marker("postgres") is None:
        pytest.fail("the postgres fixture is only for tests marked @pytest.mark.postgres")
    url = _postgres_url_or_skip()

    from pytest_socket import enable_socket, socket_allow_hosts

    enable_socket()
    socket_allow_hosts(LOCALHOST, allow_unix_socket=True)

    downgrade(url)  # start clean even if an earlier run died halfway
    migrate(url)
    engine = create_engine(url)
    try:
        yield engine
    finally:
        engine.dispose()
        downgrade(url)


def mark_verified(db: Session, email: str, status: str = "valid") -> None:
    """Record a fresh verification result for an address (M20), as the verifier would."""
    from datetime import datetime, timezone

    import models

    address = email.strip().lower()
    row = db.query(models.EmailVerification).filter_by(email=address).one_or_none()
    if row is None:
        row = models.EmailVerification(email=address)
        db.add(row)
    row.status = status
    row.provider = "test"
    row.verified_at = datetime.now(timezone.utc)
    db.commit()


@pytest.fixture(autouse=True)
def _no_saved_settings() -> Iterator[None]:
    """Each test starts and ends with no dashboard settings laid over the config (M33)."""
    from consultancy import loader

    loader.set_provider(None)
    yield
    loader.set_provider(None)


@pytest.fixture(autouse=True)
def _no_saved_credentials() -> Iterator[None]:
    """Each test starts with no keys saved in Settings, so env vars apply (M38)."""
    from services import credentials

    credentials.reset_memory()
    yield
    credentials.reset_memory()


@pytest.fixture
def guard_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Turn the M55 security screen off, to test the defences behind it on their own."""
    from services import guard

    real = guard._settings
    monkeypatch.setattr(guard, "_settings", lambda: real().model_copy(update={"enabled": False}))
