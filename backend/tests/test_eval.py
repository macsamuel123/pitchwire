"""M18: the eval harness — labelled leads in config, ``make eval`` metrics, Langfuse scores."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from cli import eval as eval_cli
from consultancy import check, loader
from consultancy.loader import ConfigError, eval_label_problems, load_config
from fakes.langfuse import FakeLangfuse
from fakes.llm import fake_llm
from services import eval_harness, llm, pricing, scorer

DEMO = loader.REPO_ROOT / "config.demo"
ACME = Path(__file__).parent / "fixtures" / "configs" / "acme_legal_ops"

# acme's pack scores two dimensions on 1-5; tiers Early (0+) and Mature (60+).
LOW = json.dumps({"intake": 1, "reporting": 1})  # total 0 -> Early
HIGH = json.dumps({"intake": 5, "reporting": 5})  # total 100 -> Mature


def _copy(tmp_path: Path, source: Path = DEMO) -> Path:
    folder = tmp_path / "cfg"
    shutil.copytree(source, folder)
    return folder


def _write_eval(folder: Path, lines: list[str]) -> None:
    (folder / "eval").mkdir(exist_ok=True)
    (folder / "eval" / "leads.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _row(**overrides: Any) -> str:
    row = {
        "id": "x-1",
        "company_name": "Example Co",
        "job_title": "Analyst",
        "expected_tier": "Early",
        "expected_signal": "GENERAL_OPERATIONS",
    }
    row.update(overrides)
    return json.dumps(row)


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str]:
    code = eval_cli.main(list(args))
    out = capsys.readouterr()
    return code, out.out + out.err


# ── M18-C1: the labelled set lives in config and is validated ─────────────────


def test_m18_c1_the_demo_holds_at_least_ten_valid_labelled_leads() -> None:
    config = load_config(DEMO)
    assert len(config.eval_leads) >= 10
    assert len({lead.id for lead in config.eval_leads}) == len(config.eval_leads)
    assert eval_label_problems(config) == []
    domains = [lead.company_domain for lead in config.eval_leads if lead.company_domain]
    assert domains and all(domain.endswith(".example") for domain in domains)


def test_m18_c1_a_folder_without_an_eval_file_loads_with_an_empty_set(tmp_path: Path) -> None:
    folder = _copy(tmp_path)
    shutil.rmtree(folder / "eval")
    assert load_config(folder).eval_leads == []


def test_m18_c1_a_bad_line_is_named(tmp_path: Path) -> None:
    folder = _copy(tmp_path)
    _write_eval(folder, [_row(), "{not json"])
    with pytest.raises(ConfigError, match=r"eval/leads.jsonl: line 2: not valid JSON"):
        load_config(folder)


@pytest.mark.parametrize(
    ("line", "message"),
    [
        (_row(expected_signal="lower_case"), "expected_signal"),
        (_row(expected_tier=""), "expected_tier"),
        (json.dumps({"id": "x-1", "company_name": "A"}), "job_title"),
        (_row(extra="field"), "extra"),
    ],
)
def test_m18_c1_the_schema_rejects_a_malformed_lead(
    tmp_path: Path, line: str, message: str
) -> None:
    folder = _copy(tmp_path)
    _write_eval(folder, [line])
    with pytest.raises(ConfigError, match=message):
        load_config(folder)


def test_m18_c1_a_repeated_id_is_rejected(tmp_path: Path) -> None:
    folder = _copy(tmp_path)
    _write_eval(folder, [_row(), _row()])
    with pytest.raises(ConfigError, match="'x-1' is used twice"):
        load_config(folder)


def test_m18_c1_the_same_posting_under_two_ids_is_rejected(tmp_path: Path) -> None:
    """Found in the break-it round: a copied lead with a new id ran and inflated accuracy."""
    folder = _copy(tmp_path)
    _write_eval(
        folder,
        [_row(), _row(id="x-2", company_name="  example co ", job_title="ANALYST")],
    )
    with pytest.raises(ConfigError, match="'x-1' and 'x-2' are the same posting"):
        load_config(folder)


def test_m18_c1_same_company_different_role_is_fine(tmp_path: Path) -> None:
    folder = _copy(tmp_path)
    _write_eval(folder, [_row(), _row(id="x-2", job_title="Data Engineer")])
    assert len(load_config(folder).eval_leads) == 2


def test_m18_c1_labels_the_config_cant_produce_fail_config_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _copy(tmp_path)
    _write_eval(
        folder,
        [
            _row(expected_tier="Legendary"),
            _row(id="x-2", job_title="Planner", expected_signal="NOPE"),
        ],
    )
    assert check.main([str(folder)]) == 1
    err = capsys.readouterr().err
    assert "x-1: expected_tier 'Legendary' is not a tier of the active pack" in err
    assert "x-2: expected_signal 'NOPE' is not a signal category" in err


# ── M18-C2: make eval runs variants and prints the metrics ────────────────────


@pytest.fixture
def acme(config_override, db: Session):  # type: ignore[no-untyped-def]
    """The three acme leads: two classify by keyword, one falls back; all three are correct."""
    return config_override("acme_legal_ops")


def test_m18_c2_prints_tier_and_signal_accuracy_and_cost_for_a_known_set(
    acme: Any, db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_llm.scripts["eval"] = [LOW, HIGH, HIGH]  # acme-3 expects Early, so one tier miss
    code, out = _run(capsys, "--models", "model-a")
    assert code == 0, out
    usage = db.scalars(select(models.LlmUsage).where(models.LlmUsage.feature == "eval")).all()
    assert len(usage) == 3 and {u.model for u in usage} == {"model-a"}
    per_lead = round(sum(u.cost_micros for u in usage) / 3)
    line = next(line for line in out.splitlines() if line.startswith("model-a / default"))
    assert re.search(r"\b2/3 67%\s+3/3 100%\s+0\s+\$" + re.escape(f"{per_lead / 1e6:.6f}"), line)
    assert "acme-3: tier Mature (expected Early)" in out


def test_m18_c2_every_call_is_feature_eval_in_one_cron_eval_run(
    acme: Any, db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = _run(capsys, "--models", "model-a,model-b", "--prompt-variant", "default,strict")
    assert code == 0, out
    runs = db.scalars(select(models.Run).where(models.Run.name == "cron:eval")).all()
    assert len(runs) == 1 and runs[0].status == "completed"
    usage = db.scalars(select(models.LlmUsage)).all()
    assert len(usage) == 2 * 2 * 3
    assert {u.feature for u in usage} == {"eval"} and {u.run_id for u in usage} == {runs[0].id}
    assert {u.route_reason for u in usage} == {"model set by caller"}
    for name in ("model-a / default", "model-a / strict", "model-b / default", "model-b / strict"):
        assert name in out
    # the strict variant really sends a different prompt
    prompts_ = {c["prompt"] for c in fake_llm.calls if c["model"] == "model-a"}
    assert len(prompts_) == 6


def test_m18_c2_the_default_variant_is_the_pipelines_scoring_prompt(acme: Any) -> None:
    item = acme.eval_leads[0]
    lead = eval_harness._lead(item)
    pack = acme.scoring.active()
    variant = eval_harness.template_for("default")
    assert scorer.build_prompt(lead, pack, variant) == scorer.build_prompt(lead, pack)


def test_m18_c2_without_models_it_uses_the_scoring_model(
    acme: Any, db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = _run(capsys)
    assert code == 0, out
    assert {c["model"] for c in fake_llm.calls} == {llm.model_for("fast")}


def test_m18_c2_a_model_named_twice_runs_once(
    acme: Any, db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "--models", "model-a,model-a")
    assert len(fake_llm.calls) == 3


def test_m18_c2_an_unknown_variant_stops_before_any_call(
    acme: Any, db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = _run(capsys, "--prompt-variant", "default,nope")
    assert code == 1
    assert "prompt variant 'nope' has no template backend/prompts/scoring_nope.j2" in out
    assert fake_llm.calls == []
    # checked before the run opens, so no empty failed run is left behind
    assert db.scalars(select(models.Run)).all() == []


def test_m18_c2_an_unscorable_reply_counts_as_failed_not_a_crash(
    acme: Any, db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_llm.scripts["eval"] = [LOW, "no json here", LOW]
    code, out = _run(capsys, "--models", "model-a")
    assert code == 0
    line = next(line for line in out.splitlines() if line.startswith("model-a / default"))
    assert re.search(r"\b2/3 67%\s+3/3 100%\s+1\s", line)
    assert "acme-2: tier unscored (expected Mature)" in out


def test_m18_c2_a_spend_cap_stops_it_with_the_rows_that_finished(
    acme: Any, db: Session, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_llm.scripts["eval"] = [LOW, LOW, LOW]
    # Room for one worst-case call plus a little: the second call trips the per-run cap.
    item = acme.eval_leads[0]
    prompt = scorer.build_prompt(eval_harness._lead(item), acme.scoring.active())
    worst = pricing.estimate_complete_micros("model-a", len(prompt), scorer.SCORING_MAX_TOKENS)
    monkeypatch.setenv("MAX_COST_PER_RUN_USD", f"{worst * 1.1 / 1_000_000:.6f}")
    code, out = _run(capsys, "--models", "model-a")
    assert code == 2
    assert "Stopped: the per_run cap was reached" in out
    assert re.search(r"model-a / default\s+1/1 100%", out)  # the finished lead is shown
    assert len(fake_llm.calls) == 1
    run = db.scalars(select(models.Run).where(models.Run.name == "cron:eval")).one()
    assert run.status == "budget_exceeded"


def test_m18_c2_ctrl_c_halfway_prints_what_finished_and_marks_the_run_failed(
    acme: Any, db: Session, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    real = eval_harness.run_lead
    done: list[str] = []

    def stop_on_third(item: Any, *args: Any) -> Any:
        if len(done) == 2:
            raise KeyboardInterrupt
        done.append(item.id)
        return real(item, *args)

    monkeypatch.setattr(eval_harness, "run_lead", stop_on_third)
    code, out = _run(capsys, "--models", "model-a")
    assert code == 130
    assert re.search(r"model-a / default\s+\d/2 ", out)  # two leads finished, shown as x/2
    assert "Stopped by Ctrl-C" in out
    run = db.scalars(select(models.Run).where(models.Run.name == "cron:eval")).one()
    assert run.status == "failed"
    assert len(db.scalars(select(models.LlmUsage)).all()) == 2  # the finished calls are kept


def test_m18_c2_running_it_twice_makes_two_runs_and_the_same_numbers(
    acme: Any, db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    _, first = _run(capsys, "--models", "model-a")
    _, second = _run(capsys, "--models", "model-a")
    table = [line for line in first.splitlines() if line.startswith("model-a")]
    assert table == [line for line in second.splitlines() if line.startswith("model-a")]
    runs = db.scalars(select(models.Run).where(models.Run.name == "cron:eval")).all()
    assert len(runs) == 2 and len({r.session_id for r in runs}) == 2
    assert db.scalars(select(models.Lead)).all() == []  # eval leads are never stored as leads


# ── M18-C3: scores go to Langfuse, and nothing breaks without it ──────────────


def test_m18_c3_posts_one_tier_and_one_signal_score_per_lead_per_variant(
    acme: Any, db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    client = FakeLangfuse()
    llm.set_langfuse_client(client)
    fake_llm.scripts["eval"] = [LOW, HIGH, HIGH, LOW, HIGH, LOW]
    code, out = _run(capsys, "--models", "model-a", "--prompt-variant", "default,strict")
    assert code == 0, out
    assert len(client.generations) == 6
    by_trace: dict[str, dict[str, float]] = {}
    for score in client.scores:
        by_trace.setdefault(score["trace_id"], {})[score["name"]] = score["value"]
        assert score["data_type"] == "NUMERIC"
    assert set(by_trace) == {g.trace_id for g in client.generations}  # one trace per lead+variant
    assert all(set(names) == {"tier_match", "signal_match"} for names in by_trace.values())
    tiers = [by_trace[g.trace_id]["tier_match"] for g in client.generations]
    assert tiers == [1.0, 1.0, 0.0, 1.0, 1.0, 1.0]
    assert client.scores[0]["observation_id"] == client.generations[0].id
    assert client.scores[0]["comment"] == "acme-1: model-a / default"
    assert client.flushes >= 1


def test_m18_c3_the_run_completes_with_the_langfuse_keys_unset(
    acme: Any, db: Session, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    llm.reset_langfuse_client()
    for name in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_HOST"):
        monkeypatch.delenv(name, raising=False)
    built: list[dict[str, Any]] = []
    monkeypatch.setattr(llm, "langfuse_factory", lambda **kw: built.append(kw))
    code, out = _run(capsys, "--models", "model-a")
    assert code == 0, out
    assert built == []  # no client was ever constructed
    assert "model-a / default" in out


def test_m18_c3_a_langfuse_error_on_a_score_never_stops_the_eval(
    acme: Any, db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    class ScoreFails(FakeLangfuse):
        def create_score(self, **kwargs: Any) -> None:
            raise RuntimeError("langfuse down")

    llm.set_langfuse_client(ScoreFails())
    code, out = _run(capsys, "--models", "model-a")
    assert code == 0 and "model-a / default" in out


def test_m18_c3_a_score_is_skipped_when_the_call_was_not_traced() -> None:
    call = llm.CallRecord("eval", "m", 0, trace_id=None, observation_id=None)
    llm.set_langfuse_client(FakeLangfuse())
    assert llm.post_score(call, "tier_match", 1.0) is False


def test_m58_c3_the_eval_stops_at_the_first_missing_key(
    acme: Any, db: Session, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Found running it for real: with no key, every lead failed with the same warning."""
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    code, out = _run(capsys, "--models", "model-a", "--prompt-variant", "default,strict")
    assert code == 3
    assert "Stopped: No Anthropic key is set" in out
    assert out.count("WARNING") == 0
    run = db.scalars(select(models.Run).where(models.Run.name == "cron:eval")).one()
    assert run.status == "failed"
