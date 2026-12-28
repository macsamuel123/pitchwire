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
from jinja2.sandbox import SandboxedEnvironment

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


def templates() -> list[str]:
    """Every template file name in backend/prompts/ (the eval harness checks variants, M18)."""
    return list(_environment().list_templates())


def render(name: str, **variables: Any) -> str:
    """Render ``backend/prompts/<name>`` with the given variables."""
    return _environment().get_template(name).render(**variables).strip()


@lru_cache(maxsize=1)
def _config_environment() -> SandboxedEnvironment:
    return SandboxedEnvironment(undefined=StrictUndefined, autoescape=False)


def render_config_template(source: str, **variables: Any) -> str:
    """Render a template written in the consultancy config (a rubric or the email footer).

    The operator writes these, but they run sandboxed anyway; lead text is still only ever a
    variable, never part of ``source``.
    """
    return _config_environment().from_string(source).render(**variables).strip()
