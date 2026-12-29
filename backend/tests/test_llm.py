"""M2-C1 to M2-C4: the LLM wrapper, its tracing and its masking."""

from __future__ import annotations

import ast
import logging
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

import models
from fakes.langfuse import FakeLangfuse, RaisingLangfuse
from fakes.llm import fake_llm
from services import budget, llm

BACKEND_DIR = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".venv", "tests", "alembic", "__pycache__", "node_modules"}


def _python_files() -> list[Path]:
    return [
        path
        for path in BACKEND_DIR.rglob("*.py")
        if not SKIP_DIRS.intersection(path.relative_to(BACKEND_DIR).parts)
    ]


def _imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def test_only_llm_module_imports_provider_sdks_M2_C1() -> None:
    offenders = [
        str(path.relative_to(BACKEND_DIR))
        for path in _python_files()
        if path.relative_to(BACKEND_DIR) != Path("services/llm.py")
        and {"anthropic", "openai"} & _imported_roots(path)
    ]
    assert offenders == []


def test_complete_outside_run_scope_is_refused_M2_C1(db_engine: Engine) -> None:
    with pytest.raises(budget.NoRunScope):
        llm.complete("pitch", "hello", max_tokens=10)
    assert fake_llm.calls == []


def test_complete_and_embed_require_feature_M2_C1(db_engine: Engine) -> None:
    with pytest.raises(TypeError):
        llm.complete(prompt="hello", max_tokens=10)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        llm.embed(text="hello")  # type: ignore[call-arg]


def test_each_call_writes_one_usage_row_M2_C6(db_engine: Engine, db: Session) -> None:
    with budget.run_scope("api:test") as run:
        llm.complete("pitch", "hello world", max_tokens=50)
        llm.embed("lead_embedding", "some job description")
    rows = db.execute(select(models.LlmUsage).order_by(models.LlmUsage.id)).scalars().all()
    assert [(r.run_id, r.feature) for r in rows] == [
        (run.run_id, "pitch"),
        (run.run_id, "lead_embedding"),
    ]
    assert rows[0].model == "claude-sonnet-4-6"
    assert rows[1].model == "text-embedding-3-small"
    assert all(isinstance(r.cost_micros, int) and r.cost_micros > 0 for r in rows)
    assert db.get(models.Run, run.run_id).status == "completed"  # type: ignore[union-attr]


def test_generation_is_traced_with_tags_session_usage_and_cost_M2_C2(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "dev")
    fake = FakeLangfuse()
    llm.set_langfuse_client(fake)
    with budget.run_scope("api:generate_pitch") as run:
        # "scoring" asks for the fast tier and isn't person-facing, so the router keeps it (M55).
        llm.complete("scoring", "score this", max_tokens=100, tier="fast")

    assert len(fake.generations) == 1
    generation = fake.generations[0]
    assert generation.start["model"] == "claude-haiku-4-5-20251001"
    assert generation.trace_updates == [
        {
            "name": "api:generate_pitch",
            "session_id": run.session_id,
            "tags": ["project=pitchwire", "feature=scoring", "environment=dev"],
        }
    ]
    update = generation.updates[0]
    assert set(update["usage_details"]) == {"input", "output"}
    assert update["usage_details"]["input"] > 0
    assert update["cost_details"]["total"] > 0
    assert generation.ended


def test_trace_payload_is_masked_M2_C3(db_engine: Engine) -> None:
    fake = FakeLangfuse()
    llm.set_langfuse_client(fake)
    prompt = "Email jane@client.example or call +1 415 555 0100. " + "x" * 5000
    with budget.run_scope("api:test"):
        llm.complete("pitch", prompt, max_tokens=10, system="Reply to jane@client.example")

    payload = repr(fake.generations[0].start) + repr(fake.generations[0].updates)
    assert "jane@client.example" not in payload
    assert "415 555 0100" not in payload
    assert "[email]" in payload and "[phone]" in payload
    sent_prompt = fake.generations[0].start["input"]["prompt"]
    assert len(sent_prompt) <= llm.MAX_TRACE_CHARS + len(llm.TRUNCATION_MARK)


def test_mask_handles_nested_data_M2_C3() -> None:
    masked = llm.mask({"a": ["bob@x.example", {"b": "555-123-4567"}], "n": 3})
    assert masked == {"a": ["[email]", {"b": "[phone]"}], "n": 3}


def test_complete_works_with_langfuse_keys_unset_M2_C4(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_HOST"):
        monkeypatch.delenv(name, raising=False)
    llm.reset_langfuse_client()
    with budget.run_scope("api:test"):
        text = llm.complete("pitch", "hello", max_tokens=10)
    assert text == "Fake pitch response."
    assert llm._get_langfuse() is None


def test_failing_langfuse_never_breaks_a_call_M2_C4(
    db_engine: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    llm.set_langfuse_client(RaisingLangfuse())
    with caplog.at_level(logging.WARNING, logger="services.llm"):
        with budget.run_scope("api:test"):
            text = llm.complete("pitch", "hello", max_tokens=10)
            llm.flush()
    assert text == "Fake pitch response."
    assert any(record.levelno == logging.WARNING for record in caplog.records)


# ── M58: the Anthropic SDK and clear provider errors ─────────────────────────


def test_m58_c1_the_installed_sdk_can_list_models_for_the_key_test() -> None:
    """The key test lists models; the SDK pinned before M58 had no models resource, so every
    Test press failed and looked like a refused key."""
    import anthropic

    client = anthropic.Anthropic(api_key="sk-ant-test")
    assert callable(getattr(getattr(client, "models", None), "list", None))


def _real_providers(monkeypatch: pytest.MonkeyPatch, key: str | None) -> None:
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    if key is None:
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    else:
        monkeypatch.setenv("ANTHROPIC_API_KEY", key)


def test_m58_c2_a_missing_key_says_so_and_calls_nothing(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.errors import ProviderUnavailable

    _real_providers(monkeypatch, None)
    monkeypatch.setattr(llm, "_anthropic", lambda: pytest.fail("the SDK must not be called"))
    with budget.run_scope("api:test"), pytest.raises(ProviderUnavailable, match="No Anthropic key"):
        llm.complete("pitch", "hi", max_tokens=10)


@pytest.mark.parametrize(
    ("error", "kind", "message"),
    [
        ("AuthenticationError", "unavailable", "Anthropic refused the key"),
        ("APIConnectionError", "unavailable", "Couldn't reach Anthropic"),
        ("InternalServerError", "error", "Anthropic call failed (InternalServerError)"),
    ],
)
def test_m58_c2_a_failed_call_says_why_from_the_error_type_only(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch, error: str, kind: str, message: str
) -> None:
    from services.errors import ProviderError, ProviderUnavailable

    raised = type(error, (Exception,), {})

    class _Client:
        class messages:  # noqa: N801
            @staticmethod
            def create(**kwargs: object) -> None:
                raise raised("provider text with sk-ant-secret")

    _real_providers(monkeypatch, "sk-ant-test")
    monkeypatch.setattr(llm, "_anthropic", lambda: _Client())
    with budget.run_scope("api:test"), pytest.raises(ProviderError) as caught:
        llm.complete("pitch", "hi", max_tokens=10)
    assert str(caught.value).startswith(message)
    assert isinstance(caught.value, ProviderUnavailable) is (kind == "unavailable")
    assert "sk-ant" not in str(caught.value)
