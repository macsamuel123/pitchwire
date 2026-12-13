"""Model prices in integer micro-dollars (1 USD = 1,000,000 micros) per million tokens.

Model IDs may appear only here and in ``services/llm.py`` (INV-5). Prices are the public list
prices for each model. An unknown model is priced at the most expensive entry, so the budget
guard errs on the side of stopping.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

MICROS_PER_USD = 1_000_000
TOKENS_PER_MILLION = 1_000_000

# The models the existing services used before this wrapper existed. They are the defaults for
# LLM_MODEL_DEFAULT (pitch and deck HTML) and LLM_MODEL_FAST (research, use cases, scoring,
# noise gate), so behaviour does not change.
DEFAULT_MODEL = "claude-sonnet-4-6"
FAST_MODEL = "claude-haiku-4-5-20251001"
EMBEDDING_MODEL = "text-embedding-3-small"


@dataclass(frozen=True)
class Price:
    input_micros_per_mtok: int
    output_micros_per_mtok: int


PRICES: dict[str, Price] = {
    DEFAULT_MODEL: Price(input_micros_per_mtok=3_000_000, output_micros_per_mtok=15_000_000),
    FAST_MODEL: Price(input_micros_per_mtok=1_000_000, output_micros_per_mtok=5_000_000),
    EMBEDDING_MODEL: Price(input_micros_per_mtok=20_000, output_micros_per_mtok=0),
}

_MOST_EXPENSIVE = Price(
    input_micros_per_mtok=max(p.input_micros_per_mtok for p in PRICES.values()),
    output_micros_per_mtok=max(p.output_micros_per_mtok for p in PRICES.values()),
)


def price_for(model: str) -> Price:
    """The price of ``model``. Unknown models get the most expensive price and a WARNING."""
    price = PRICES.get(model)
    if price is None:
        logger.warning("No price for model %r; using the most expensive entry", model)
        return _MOST_EXPENSIVE
    return price


def _ceil_div(numerator: int, denominator: int) -> int:
    return -(-numerator // denominator)


def tokens_cost_micros(tokens: int, micros_per_mtok: int) -> int:
    """Cost of ``tokens`` at a per-million price, rounded up to a whole micro-dollar."""
    return _ceil_div(tokens * micros_per_mtok, TOKENS_PER_MILLION)


def estimate_tokens(chars: int) -> int:
    """Worst-case token count for ``chars`` characters of text: ``ceil(chars / 4)``."""
    return _ceil_div(chars, 4)


def estimate_complete_micros(model: str, prompt_chars: int, max_tokens: int) -> int:
    """``ceil(prompt_chars / 4) x input price + max_tokens x output price``."""
    price = price_for(model)
    return tokens_cost_micros(
        estimate_tokens(prompt_chars), price.input_micros_per_mtok
    ) + tokens_cost_micros(max_tokens, price.output_micros_per_mtok)


def estimate_embed_micros(model: str, chars: int) -> int:
    """``ceil(chars / 4) x input price``."""
    return tokens_cost_micros(estimate_tokens(chars), price_for(model).input_micros_per_mtok)


def actual_cost_micros(model: str, input_tokens: int, output_tokens: int) -> int:
    price = price_for(model)
    return tokens_cost_micros(input_tokens, price.input_micros_per_mtok) + tokens_cost_micros(
        output_tokens, price.output_micros_per_mtok
    )


def format_usd(micros: int, places: int = 2) -> str:
    """Display only: integer micros as USD."""
    return f"${micros / MICROS_PER_USD:,.{places}f}"
