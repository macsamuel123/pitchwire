"""M2-C14: OBSERVABILITY.md documents the wrapper, caps, masking, alert and ``make cost``."""

from __future__ import annotations

from pathlib import Path

DOC = Path(__file__).resolve().parents[2] / "docs" / "OBSERVABILITY.md"


def test_doc_names_every_cap_and_rule_M2_C14() -> None:
    text = DOC.read_text(encoding="utf-8")
    for required in (
        "MAX_COST_PER_RUN_USD",
        "MAX_COST_PER_DAY_USD",
        "MAX_SEARCH_CALLS_PER_RUN",
        "MAX_ENRICH_CALLS_PER_RUN",
        "MAX_PAID_API_CALLS_PER_DAY",
        "services/llm.py",
        "services/paid_api.py",
        "project=pitchwire",
        "[email]",
        "[phone]",
        "4,000",
        "ceil(prompt_chars / 4)",
        "OWNER_ALERT_WEBHOOK_URL",
        "make cost",
    ):
        assert required in text, required
