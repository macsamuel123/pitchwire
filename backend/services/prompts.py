"""Render the prompt templates in backend/prompts/ (M9).

Templates use Jinja2 with StrictUndefined, so a missing variable fails loudly instead of
rendering as an empty string. Lead, job and contact text is always passed in as variables and
never concatenated into template source, so text like ``{{ 7*7 }}`` in a job posting stays
literal.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


@lru_cache(maxsize=1)
def _environment() -> Environment:
    return Environment(
        loader=FileSystemLoader(PROMPTS_DIR),
        undefined=StrictUndefined,
        autoescape=False,  # prompts are plain text; the deck template escapes HTML itself
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=False,
    )


def render(name: str, **variables: Any) -> str:
    """Render ``backend/prompts/<name>`` with the given variables."""
    return _environment().get_template(name).render(**variables).strip()
