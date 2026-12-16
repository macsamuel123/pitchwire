"""Classify a posting into one of the consultancy's signal categories from signals.yaml (M12)."""

from __future__ import annotations

import re

from consultancy.loader import get_config
from consultancy.schema import Signals


def keyword_hits(text: str, keyword: str) -> bool:
    """Case-insensitive whole-word match, so "TMS" does not match inside "items"."""
    return re.search(rf"(?<![a-z0-9]){re.escape(keyword.lower())}(?![a-z0-9])", text) is not None


def classify(text: str, signals: Signals | None = None) -> str:
    """The category key with the most keyword hits; ties go to the earlier category in config.

    Returns ``fallback_category`` when no keyword matches.
    """
    signals = signals or get_config().signals
    lowered = text.lower()
    best_key, best_hits = signals.fallback_category, 0
    for category in signals.categories:
        hits = sum(1 for keyword in category.keywords if keyword_hits(lowered, keyword))
        if hits > best_hits:
            best_key, best_hits = category.key, hits
    return best_key
