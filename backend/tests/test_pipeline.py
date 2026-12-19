"""M14: pipeline stages, the lead status machine, contact country and pagination."""

from __future__ import annotations

import asyncio
import itertools
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from conftest import downgrade, mark_verified, migrate
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

import models
from fakes.llm import fake_llm
from models import LeadStatus
from services import budget, contact_finder, job_searcher, lead_status, pipeline
from services.errors import IllegalTransition
from services.sources import SOURCES

STATUSES = list(LeadStatus)
APOLLO = "https://api.apollo.io/"
HUNTER = "https://api.hunter.io/"


def _lead(db: Session, status: LeadStatus = LeadStatus.DRAFT, **fields: Any) -> models.Lead:
    values: dict[str, Any] = {
        "company_name": "Riverbend Foods",
        "job_title": "Inventory Analyst",
        "company_domain": "riverbend.example",
        "raw_jd": "Safety stock and replenishment by hand.",
        "status": status,
    }
    values.update(fields)
    lead = models.Lead(**values)
    db.add(lead)
    db.commit()
    return lead


def _events(db: Session, lead_id: int) -> list[tuple[str, str | None, str | None]]:
    rows = db.execute(
        select(models.LeadEvent)
        .where(models.LeadEvent.lead_id == lead_id)
        .order_by(models.LeadEvent.id)
    ).scalars()
    return [(r.type, r.from_status, r.to_status) for r in rows]


def _stage_status(db: Session, lead_id: int) -> dict[str, str]:
    return {s["stage"]: s["status"] for s in pipeline.stages(db, lead_id)}


@pytest.fixture
def no_enrichment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("APOLLO_API_KEY", "HUNTER_API_KEY"):
        monkeypatch.delenv(name, raising=False)


# ── M14-C2: the migration ─────────────────────────────────────────────────────


def _migration() -> Any:
    import importlib.util

    path = Path(__file__).parents[1] / "alembic/versions/009_stages_status_country.py"
    spec = importlib.util.spec_from_file_location("m009", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("NEW", "DRAFT"),
        ("DRAFT", "DRAFT"),
        ("FILTERED", "REJECTED"),
        ("APPROVED", "APPROVED"),
        ("REJECTED", "REJECTED"),
        ("SENT", "SENT"),
        ("SOMETHING_ELSE", "DRAFT"),
    ],
)
def test_status_mapping_M14_C2(tmp_path: Path, old: str, new: str) -> None:
    url = f"sqlite:///{tmp_path / 'm.db'}"
    migrate(url, "008")
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO leads (id, company_name, job_title, status, draft_pitch_text, "
                    "created_at) VALUES (1, 'A', 'B', :s, 'Hello', :now)"
                ),
                {"s": old, "now": datetime(2026, 12, 1)},
            )
            conn.execute(
                text(
                    "INSERT INTO lead_scores (lead_id, pack_id, dimension_scores, total, tier, "
                    "scored_at) VALUES (1, 'p', '{}', 10, 'Low', :now)"
                ),
                {"now": datetime(2026, 12, 1)},
            )
        migrate(url, "009")
        with engine.begin() as conn:
            assert conn.execute(text("SELECT status FROM leads")).scalar() == new
            rows = conn.execute(text("SELECT stage, status FROM lead_stages")).all()
            stages = {row[0]: row[1] for row in rows}
        assert stages == {
            "search": "done",
            "noise_gate": "done",
            "scoring": "done",
            "contact": "pending",
            "pitch": "done",
        }
        downgrade(url, "008")
        with engine.begin() as conn:
            left = {r[0] for r in conn.execute(text("SELECT stage FROM lead_stages"))}
        assert left == {"scoring"}
        migrate(url)
    finally:
        engine.dispose()


def test_mapping_table_covers_every_old_value_M14_C2() -> None:
    module = _migration()
    assert set(module.STATUS_MAP) == {"NEW", "DRAFT", "FILTERED", "APPROVED", "REJECTED", "SENT"}
    assert set(module.STATUS_MAP.values()) == {s.value for s in LeadStatus}


def test_events_and_country_columns_exist_M14_C2(db: Session) -> None:
    lead = _lead(db)
    db.add(models.ContactIntel(lead_id=lead.id, country="CA"))
    lead_status.transition(db, lead, LeadStatus.APPROVED, actor="operator")
    db.commit()
    assert _events(db, lead.id) == [("status_change", "DRAFT", "APPROVED")]


# ── M14-C3: the state machine ─────────────────────────────────────────────────


@pytest.mark.parametrize(("old", "new"), list(itertools.product(STATUSES, STATUSES)))
def test_every_transition_pair_M14_C3(db: Session, old: LeadStatus, new: LeadStatus) -> None:
    lead = _lead(db, status=old)
    allowed = (old, new) in {
        (LeadStatus.DRAFT, LeadStatus.APPROVED),
        (LeadStatus.DRAFT, LeadStatus.REJECTED),
        (LeadStatus.APPROVED, LeadStatus.SENT),
    }
    actor = "sender" if new is LeadStatus.SENT else "operator"
    if allowed:
        lead_status.transition(db, lead, new, actor=actor)
        db.commit()
        assert lead.status is new
        assert _events(db, lead.id) == [("status_change", old.value, new.value)]
    else:
        with pytest.raises(IllegalTransition):
            lead_status.transition(db, lead, new, actor=actor)
        db.rollback()
        assert _events(db, lead.id) == []


def test_only_the_sender_sets_sent_M14_C3(db: Session) -> None:
    lead = _lead(db, status=LeadStatus.APPROVED)
    with pytest.raises(IllegalTransition, match="sender"):
        lead_status.transition(db, lead, LeadStatus.SENT, actor="operator")


@pytest.mark.parametrize(
    ("status", "action", "code"),
    [
        (LeadStatus.DRAFT, "approve", 200),
        (LeadStatus.DRAFT, "reject", 200),
        (LeadStatus.APPROVED, "approve", 409),
        (LeadStatus.APPROVED, "reject", 409),
        (LeadStatus.REJECTED, "approve", 409),
        (LeadStatus.SENT, "reject", 409),
    ],
)
def test_illegal_actions_are_409_M14_C3(
    client: TestClient, db: Session, status: LeadStatus, action: str, code: int
) -> None:
    lead = _lead(db, status=status)
    assert client.post(f"/leads/{lead.id}/{action}", json={}).status_code == code


def test_status_is_not_an_input_M14_C3(client: TestClient, db: Session) -> None:
    created = client.post(
        "/leads/", json={"company_name": "A", "job_title": "B", "status": "SENT"}
    ).json()
    assert created["status"] == "DRAFT"
    client.patch(f"/leads/{created['id']}", json={"status": "SENT"})
    assert client.get(f"/leads/{created['id']}").json()["status"] == "DRAFT"


def test_sending_needs_approval_M14_C3(client: TestClient, db: Session) -> None:
    lead = _lead(db, draft_pitch_text="Hello")
    response = client.post(
        f"/outreach/leads/{lead.id}/send-pitch",
        json={"to_email": "a@x.example", "subject": "Hi"},
    )
    assert response.status_code == 409


def test_sender_sets_sent_after_smtp_M14_C3(client: TestClient, db: Session) -> None:
    from fakes.smtp import fake_smtp

    lead = _lead(db, status=LeadStatus.APPROVED, draft_pitch_text="Hello")
    mark_verified(db, "a@x.example")
    response = client.post(
        f"/outreach/leads/{lead.id}/send-pitch",
        json={"to_email": "a@x.example", "subject": "Hi"},
    )
    assert response.status_code == 200, response.text
    db.refresh(lead)
    assert lead.status is LeadStatus.SENT
    assert _events(db, lead.id)[-1] == ("status_change", "APPROVED", "SENT")
    assert fake_smtp.sent


# ── M14-C4: editing an approved lead ──────────────────────────────────────────


def test_editing_the_pitch_resets_to_draft_M14_C4(client: TestClient, db: Session) -> None:
    lead = _lead(db, status=LeadStatus.APPROVED, draft_pitch_text="Hello")
    response = client.patch(f"/leads/{lead.id}", json={"draft_pitch_text": "Hello again"})
    assert response.json()["status"] == "DRAFT"
    assert _events(db, lead.id) == [("draft_reset", "APPROVED", "DRAFT")]


def test_same_pitch_text_keeps_approval_M14_C4(client: TestClient, db: Session) -> None:
    lead = _lead(db, status=LeadStatus.APPROVED, draft_pitch_text="Hello")
    assert (
        client.patch(f"/leads/{lead.id}", json={"draft_pitch_text": "Hello"}).json()["status"]
        == "APPROVED"
    )


def test_regenerating_or_uploading_a_deck_resets_to_draft_M14_C4(
    client: TestClient, db: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services import deck_generator

    monkeypatch.setattr(deck_generator, "STATIC_DIR", tmp_path / "decks")
    lead = _lead(db, status=LeadStatus.APPROVED, draft_pitch_text="Hello")
    assert client.post(f"/media/leads/{lead.id}/decks", json={}).status_code == 201
    db.refresh(lead)
    assert lead.status is LeadStatus.DRAFT

    lead_status.transition(db, lead, LeadStatus.APPROVED, actor="operator")
    db.commit()
    assert client.post(f"/media/leads/{lead.id}/generate-pitch", json={}).status_code == 200
    db.refresh(lead)
    assert lead.status is LeadStatus.DRAFT


def test_sending_an_edited_pitch_is_refused_M14_C4(client: TestClient, db: Session) -> None:
    lead = _lead(db, status=LeadStatus.APPROVED, draft_pitch_text="Hello")
    response = client.post(
        f"/outreach/leads/{lead.id}/send-pitch",
        json={"to_email": "a@x.example", "subject": "Hi", "body_text": "Changed"},
    )
    assert response.status_code == 409


# ── M14-C5: contact country ───────────────────────────────────────────────────


def _apollo_person(**fields: Any) -> dict[str, Any]:
    person = {"first_name": "Avery", "last_name": "Example", "email": "a@riverbend.example"}
    person.update(fields)
    return {"people": [person]}


@respx.mock
@pytest.mark.parametrize(
    ("person", "country"),
    [
        ({"country": "Canada"}, "CA"),
        ({"country": "us"}, "US"),
        ({"organization": {"country": "Germany"}}, "DE"),
        ({}, None),
        ({"country": "Atlantis"}, None),
    ],
)
def test_apollo_country_M14_C5(
    db: Session, monkeypatch: pytest.MonkeyPatch, person: dict[str, Any], country: str | None
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.setenv("APOLLO_API_KEY", "test-apollo")
    respx.post(url__startswith=APOLLO).mock(
        return_value=httpx.Response(200, json=_apollo_person(**person))
    )
    with budget.run_scope("api:test_contact"):
        found = asyncio.run(contact_finder.find_contact("riverbend.example", "Riverbend Foods"))
    assert found is not None
    assert found["country"] == country


@respx.mock
@pytest.mark.parametrize(
    ("payload", "country"),
    [
        (
            {
                "data": {
                    "country": "CA",
                    "emails": [{"value": "a@r.example", "position": "Director"}],
                }
            },
            "CA",
        ),
        ({"data": {"emails": [{"value": "a@r.example", "country": "gb"}]}}, "GB"),
        ({"data": {"emails": [{"value": "a@r.example"}]}}, None),
    ],
)
def test_hunter_country_M14_C5(
    db: Session, monkeypatch: pytest.MonkeyPatch, payload: dict[str, Any], country: str | None
) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.delenv("APOLLO_API_KEY", raising=False)
    monkeypatch.setenv("HUNTER_API_KEY", "test-hunter")
    respx.get(url__startswith=HUNTER).mock(return_value=httpx.Response(200, json=payload))
    with budget.run_scope("api:test_contact"):
        found = asyncio.run(contact_finder.find_contact("r.example", "R"))
    assert found is not None
    assert found["country"] == country


# ── M14-C6: failures, skips and retries ───────────────────────────────────────


def test_no_enrichment_keys_skips_contact_M14_C6(db: Session, no_enrichment: None) -> None:
    lead = _lead(db)
    with budget.run_scope("api:test_pipeline"):
        result = asyncio.run(pipeline.run_pipeline(db, lead))
    assert result == {
        "scoring": "done",
        "contact": "skipped",
        "research": "skipped",
        "pitch": "done",
    }


def test_provider_429_fails_only_that_stage_M14_C6(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The LLM stages use the fakes; the contact stage gets the error a 429 produces
    (find_contact raising it on a real 429 is the next test)."""
    monkeypatch.setenv("APOLLO_API_KEY", "test-apollo")
    lead = _lead(db)

    async def _429(domain: str, name: str = "") -> None:
        from services.errors import ProviderError

        raise ProviderError("Apollo returned HTTP 429")

    monkeypatch.setattr(contact_finder, "find_contact", _429)
    with budget.run_scope("api:test_pipeline"):
        result = asyncio.run(pipeline.run_pipeline(db, lead))
    assert result == {
        "scoring": "done",
        "contact": "failed",
        "research": "skipped",
        "pitch": "done",
    }
    stage = next(s for s in pipeline.stages(db, lead.id) if s["stage"] == "contact")
    assert stage["error"] == "Apollo returned HTTP 429"


@respx.mock
def test_real_apollo_429_raises_provider_error_M14_C6(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.errors import ProviderError

    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.setenv("APOLLO_API_KEY", "test-apollo")
    respx.post(url__startswith=APOLLO).mock(return_value=httpx.Response(429))
    with budget.run_scope("api:test_contact"), pytest.raises(ProviderError, match="429"):
        asyncio.run(contact_finder.find_contact("r.example", "R"))


def test_llm_failure_fails_scoring_and_pipeline_continues_M14_C6(
    db: Session, no_enrichment: None
) -> None:
    fake_llm.overrides["scoring"] = "not json"
    lead = _lead(db)
    with budget.run_scope("api:test_pipeline"):
        result = asyncio.run(pipeline.run_pipeline(db, lead))
    assert result == {
        "scoring": "failed",
        "contact": "skipped",
        "research": "skipped",
        "pitch": "done",
    }


def test_retry_reruns_a_failed_stage_in_a_new_run_M14_C6(
    client: TestClient, db: Session, no_enrichment: None
) -> None:
    fake_llm.overrides["scoring"] = "not json"
    lead = _lead(db)
    with budget.run_scope("api:test_pipeline"):
        asyncio.run(pipeline.run_pipeline(db, lead))
    fake_llm.overrides.clear()

    response = client.post(f"/leads/{lead.id}/stages/scoring/retry")
    assert response.status_code == 200, response.text
    stages = {s["stage"]: s["status"] for s in response.json()["stages"]}
    assert stages["scoring"] == "done"
    runs = db.execute(select(models.Run.name)).scalars().all()
    assert "api:stage_retry" in runs

    assert client.post(f"/leads/{lead.id}/stages/scoring/retry").status_code == 409
    assert client.post(f"/leads/{lead.id}/stages/search/retry").status_code == 422


# ── M14-C7: pagination ────────────────────────────────────────────────────────


def test_list_paginates_1000_leads_M14_C7(client: TestClient, db: Session) -> None:
    now = datetime.now(timezone.utc)
    db.add_all(
        models.Lead(
            company_name=f"Company {i}",
            job_title="Analyst",
            status=LeadStatus.DRAFT,
            created_at=now - timedelta(minutes=i),
        )
        for i in range(1000)
    )
    db.commit()
    page = client.get("/leads/?limit=100&offset=100").json()
    assert page["total"] == 1000
    assert len(page["items"]) == 100
    assert page["items"][0]["company_name"] == "Company 100"
    assert (page["limit"], page["offset"]) == (100, 100)
    assert client.get("/leads/?limit=101").status_code == 422
    last = client.get("/leads/?limit=100&offset=950").json()
    assert len(last["items"]) == 50


def test_status_filter_counts_only_matches_M14_C7(client: TestClient, db: Session) -> None:
    _lead(db)
    _lead(db, status=LeadStatus.APPROVED, company_name="Other")
    page = client.get("/leads/?status=approved").json()
    assert page["total"] == 1
    assert client.get("/leads/?status=NEW").status_code == 422


# ── M14-C8: end to end ────────────────────────────────────────────────────────


def test_posting_to_draft_lead_end_to_end_M14_C8(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    for source in SOURCES:
        for name in source.env_keys:
            monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FAKE_PROVIDERS", "true")
    monkeypatch.setenv("ADZUNA_APP_ID", "fake")
    monkeypatch.setenv("ADZUNA_APP_KEY", "fake")
    monkeypatch.setenv("APOLLO_API_KEY", "fake")
    from consultancy import seed

    with budget.run_scope("cli:seed"):
        seed.seed(db)  # the case studies, as `make seed` loads them

    run_id = client.post("/scraper/run", json={}).json()["run_id"]
    run = client.get(f"/scraper/runs/{run_id}").json()
    assert run["status"] == "completed", run
    assert run["counts"]["created"] == 1

    lead_id = client.get("/leads/").json()["items"][0]["id"]
    lead = client.get(f"/leads/{lead_id}").json()
    assert lead["status"] == "DRAFT"
    assert lead["signal_category"]
    assert lead["score"] is not None
    assert lead["case_study_matches"]
    assert lead["contact_email"] and lead["contact_country"] == "CA"
    assert lead["draft_pitch_text"]
    assert {s["status"] for s in lead["stages"]} <= {"done", "skipped"}
    decks = client.get(f"/media/leads/{lead_id}/decks").json()
    assert decks and decks[0]["status"] == "READY"


# ── M14-C9: interrupted runs ──────────────────────────────────────────────────


def test_a_killed_run_is_marked_interrupted_and_keeps_its_leads_M14_C9(
    db: Session, monkeypatch: pytest.MonkeyPatch, no_enrichment: None
) -> None:
    from consultancy.loader import get_config

    first_batch = [
        {
            **job_searcher._job(
                company="Riverbend Foods",
                title="Supply Chain Analyst",
                url="https://jobs.example/r/1",
                description="Warehouse and inventory reporting.",
                date_posted=datetime.now(timezone.utc).isoformat(),
            ),
            "source": "adzuna",
        }
    ]
    stalled = asyncio.Event()

    async def slow_source(source, queries, signals):  # type: ignore[no-untyped-def]
        yield first_batch
        await stalled.wait()  # the "slow" second call never returns
        yield []

    monkeypatch.setattr(job_searcher, "_fetch_batches", slow_source)
    monkeypatch.setenv("ADZUNA_APP_ID", "fake")
    monkeypatch.setenv("ADZUNA_APP_KEY", "fake")
    run_id = budget.create_run("api:scraper_run", status="running")
    state = budget.RunState(run_id=run_id, name="api:scraper_run", session_id="s")

    async def kill_partway() -> dict[str, Any]:
        token = budget._current_run.set(state)
        try:
            task = asyncio.create_task(job_searcher.run_search_cycle())
            for _ in range(200):  # wait until the first batch has been counted
                await asyncio.sleep(0.01)
                db.expire_all()
                row = db.get(models.Run, run_id)
                if row and row.summary and row.summary["counts"]["created"] == 1:
                    break
            row = db.get(models.Run, run_id)
            assert row is not None
            saved = dict(row.summary)
            task.cancel()  # the server dies; no status update runs
            return saved
        finally:
            budget._current_run.reset(token)

    saved = asyncio.run(kill_partway())
    assert saved["counts"]["created"] == 1, "counts are stored as the run goes"
    db.expire_all()
    assert db.get(models.Run, run_id).status == "running"  # type: ignore[union-attr]

    assert job_searcher.mark_interrupted_runs(db) == 1  # what startup does
    db.expire_all()
    assert db.get(models.Run, run_id).status == "interrupted"  # type: ignore[union-attr]
    leads = db.execute(select(models.Lead)).scalars().all()
    assert [lead.company_name for lead in leads] == ["Riverbend Foods"]
    assert get_config().signals  # config untouched


def test_startup_marks_interrupted_runs_M14_C9(client: TestClient, db: Session) -> None:
    run_id = budget.create_run("cron:job_search", status="running")
    with client:  # runs the app lifespan, as a restart would
        pass
    db.expire_all()
    assert db.get(models.Run, run_id).status == "interrupted"  # type: ignore[union-attr]


# ── M14-C10: blacklisting never deletes leads silently ────────────────────────


def test_blacklisting_flags_open_leads_without_touching_them_M14_C10(
    client: TestClient, db: Session
) -> None:
    open_lead = _lead(db)
    sent = _lead(db, status=LeadStatus.SENT, job_url="https://jobs.example/sent")
    response = client.post("/blacklist/", json={"name": "Riverbend Foods", "type": "company"})
    assert response.json()["open_lead_ids"] == [open_lead.id]
    assert db.get(models.Lead, open_lead.id) is not None
    assert db.get(models.Lead, sent.id).status is LeadStatus.SENT  # type: ignore[union-attr]
    detail = client.get(f"/leads/{open_lead.id}").json()
    assert detail["blacklisted_as"] == "Riverbend Foods"
    assert detail["status"] == "DRAFT"
    assert (
        client.post(f"/leads/{open_lead.id}/reject", json={"reason": "Blacklisted"}).json()[
            "status"
        ]
        == "REJECTED"
    )
