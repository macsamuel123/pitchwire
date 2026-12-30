"""The prompt optimizer (cli.optimize / services.optimizer): rewrite the scoring prompt,
score candidates on the labelled leads, keep the best, and leave no temp templates behind."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.orm import Session

from cli import optimize as optimize_cli
from fakes.llm import fake_llm
from services import budget, optimizer, prompts

VALID = "Score {{ lead.company_name }} for {{ company.name }}. Return the JSON object."
INVALID = "Score {{ a_variable_that_is_not_defined }}."


def _candidates(*sources: str) -> str:
    return "".join(f"<candidate>\n{src}\n</candidate>\n" for src in sources)


@pytest.fixture
def acme(config_override, db: Session):  # type: ignore[no-untyped-def]
    """The acme fixture config, which ships labelled eval leads (same as the harness tests)."""
    return config_override("acme_legal_ops")


def _leftover_candidates() -> list[Path]:
    return list(prompts.PROMPTS_DIR.glob("scoring_cand*.j2"))


def test_a_candidate_that_will_not_render_is_dropped(acme: Any, db: Session) -> None:
    fake_llm.overrides["optimize"] = _candidates(VALID, INVALID)
    with budget.run_scope("cron:optimize"):
        result = optimizer.optimize(count=2)
    # default plus the one candidate that rendered; the broken one never gets scored.
    assert {r.prompt_variant for r in result.results} == {"default", "cand0"}
    assert result.best_variant in {"default", "cand0"}


def test_no_temp_templates_are_left_behind(acme: Any, db: Session) -> None:
    fake_llm.overrides["optimize"] = _candidates(VALID, INVALID)
    with budget.run_scope("cron:optimize"):
        optimizer.optimize(count=2)
    assert _leftover_candidates() == []


def test_no_candidates_is_an_error(acme: Any, db: Session) -> None:
    fake_llm.overrides["optimize"] = "the model forgot the tags"
    with budget.run_scope("cron:optimize"), pytest.raises(optimizer.OptimizeError):
        optimizer.optimize(count=2)


def test_cli_writes_the_winner_for_review(
    acme: Any,
    db: Session,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    winner = optimizer.OptimizeResult(
        results=[], best_variant="cand0", best_source="A BETTER PROMPT"
    )
    monkeypatch.setattr(optimizer, "optimize", lambda **_: winner)
    out = tmp_path / "winner.j2"
    code = optimize_cli.main(["--out", str(out)])
    assert code == 0
    assert out.read_text(encoding="utf-8") == "A BETTER PROMPT"
    assert "Best: cand0" in capsys.readouterr().out


def test_cli_reports_when_nothing_beats_the_current_prompt(
    acme: Any, db: Session, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    same = optimizer.OptimizeResult(results=[], best_variant="default", best_source=None)
    monkeypatch.setattr(optimizer, "optimize", lambda **_: same)
    code = optimize_cli.main([])
    assert code == 0
    assert "No candidate beat it" in capsys.readouterr().out
