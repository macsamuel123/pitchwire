"""M2-C5 and the estimate part of M2-C8: integer micro-dollar pricing."""

from __future__ import annotations

import logging

import pytest

from services import llm, pricing


def test_existing_models_are_the_defaults_M2_C5(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_MODEL_DEFAULT", raising=False)
    monkeypatch.delenv("LLM_MODEL_FAST", raising=False)
    assert llm.model_for("default") == "claude-sonnet-4-6"
    assert llm.model_for("fast") == "claude-haiku-4-5-20251001"
    assert pricing.EMBEDDING_MODEL in pricing.PRICES


def test_known_model_price_is_integer_micros_M2_C5() -> None:
    price = pricing.price_for("claude-sonnet-4-6")
    assert (price.input_micros_per_mtok, price.output_micros_per_mtok) == (3_000_000, 15_000_000)
    # 1,000 input + 1,000 output tokens = $0.003 + $0.015 = 18,000 micros.
    assert pricing.actual_cost_micros("claude-sonnet-4-6", 1000, 1000) == 18_000


def test_unknown_model_uses_most_expensive_price_and_warns_M2_C5(
    caplog: pytest.LogCaptureFixture,
) -> None:
    most_expensive = max(
        pricing.PRICES.values(), key=lambda p: p.input_micros_per_mtok + p.output_micros_per_mtok
    )
    with caplog.at_level(logging.WARNING, logger="services.pricing"):
        assert pricing.price_for("mystery-model-9") == most_expensive
    assert "mystery-model-9" in caplog.text


def test_estimate_formula_M2_C8() -> None:
    # ceil(1001 / 4) = 251 input tokens at $3/MTok -> ceil(753) = 753 micros;
    # 400 output tokens at $15/MTok -> 6,000 micros.
    assert pricing.estimate_complete_micros("claude-sonnet-4-6", 1001, 400) == 753 + 6000
    # ceil(10 / 4) = 3 tokens at $0.02/MTok -> ceil(0.06) = 1 micro.
    assert pricing.estimate_embed_micros("text-embedding-3-small", 10) == 1


def test_format_usd_is_display_only() -> None:
    assert pricing.format_usd(1_234_567) == "$1.23"
