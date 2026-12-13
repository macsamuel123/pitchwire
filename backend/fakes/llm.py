"""Fake LLM and embeddings: deterministic output, token counts and a call log."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any

EMBEDDING_DIMS = 1536

# Canned replies by feature, shaped like what each caller parses.
CANNED: dict[str, str] = {
    "deck_research": json.dumps(
        {
            "industry": "Distribution",
            "company_profile": "A fictional company used by the fake LLM.",
            "top_pain_points": ["Pain point one", "Pain point two", "Pain point three"],
            "fit": "A fictional fit statement.",
            "urgency_signal": "A fictional urgency signal.",
        }
    ),
    "deck_use_cases": json.dumps(
        [
            {
                "title": "Fake use case",
                "their_problem": "A fictional problem.",
                "our_solution": "A fictional solution.",
                "proof_metric": "A fictional metric",
                "business_impact": "A fictional impact.",
                "source_case_study": "Fake case study",
            }
        ]
    ),
    "deck_html": "<!DOCTYPE html><html><body><h1>Fake deck</h1></body></html>",
}


@dataclass
class FakeLLM:
    calls: list[dict[str, Any]] = field(default_factory=list)

    def complete(
        self, *, model: str, system: str | None, prompt: str, max_tokens: int, feature: str
    ) -> tuple[str, int, int]:
        self.calls.append({"model": model, "feature": feature, "prompt": prompt, "system": system})
        text = CANNED.get(feature, f"Fake {feature} response.")
        input_tokens = math.ceil((len(system or "") + len(prompt)) / 4)
        output_tokens = min(max_tokens, math.ceil(len(text) / 4))
        return text, input_tokens, output_tokens


@dataclass
class FakeEmbeddings:
    calls: list[dict[str, Any]] = field(default_factory=list)

    def embed(self, *, model: str, texts: list[str]) -> tuple[list[list[float]], int]:
        self.calls.append({"model": model, "texts": list(texts)})
        vectors = [_vector(text) for text in texts]
        return vectors, sum(math.ceil(len(text) / 4) for text in texts)


def _vector(text: str) -> list[float]:
    """A deterministic unit-length vector derived from the text."""
    seed = hashlib.sha256(text.encode("utf-8")).digest()
    raw = [((seed[i % len(seed)] + i) % 251) / 250.0 - 0.5 for i in range(EMBEDDING_DIMS)]
    norm = math.sqrt(sum(x * x for x in raw)) or 1.0
    return [x / norm for x in raw]


# One shared instance each, so tests can inspect what the app sent.
fake_llm = FakeLLM()
fake_embeddings = FakeEmbeddings()
