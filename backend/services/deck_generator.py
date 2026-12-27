"""HTML pitch decks, written by the LLM in three passes from backend/prompts/deck_*.j2."""

# Pass 1, deck_research:  the fast model outlines the prospect's industry and likely problems.
# Pass 2, deck_use_cases: the fast model writes three use cases anchored to matched case studies.
# Pass 3, deck_html:      the default model writes a self-contained HTML deck around them.
#
# The company name, website, tagline and sender email all come from company.yaml. All three calls
# run inside the caller's run scope, so they share one session_id and one budget.

from __future__ import annotations

import json
import os
import re
from collections.abc import Sequence
from html import escape
from pathlib import Path
from typing import Any

import runtime
from consultancy.loader import accent_hex, get_config
from consultancy.schema import Brand
from services import credentials, html_clean, llm, prompts
from services.pitch_generator import CaseStudyMatch, LeadContext, template_variables

STATIC_DIR = Path(__file__).parent.parent / "static" / "decks"

RESEARCH_MAX_TOKENS = 1024
USE_CASES_MAX_TOKENS = 1500
HTML_MAX_TOKENS = 16000


def _parse_json(raw: str, opener: str, closer: str, default: Any) -> Any:
    """Parse JSON, tolerating a markdown fence or text around it."""
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find(opener), raw.rfind(closer) + 1
        if start < 0 or end <= start:
            return default
        try:
            return json.loads(raw[start:end])
        except json.JSONDecodeError:
            return default


def _site(website: str) -> str:
    return website.removeprefix("https://").removeprefix("http://").rstrip("/")


def _strip_fences(html: str) -> str:
    html = html.strip()
    if html.startswith("```"):
        html = html.split("\n", 1)[1] if "\n" in html else ""
    if html.endswith("```"):
        html = html[:-3]
    return html.strip()


USE_CASE_KEYS = (
    "title",
    "their_problem",
    "our_solution",
    "proof_metric",
    "business_impact",
    "source_case_study",
)


def _normalise_use_cases(raw: Any) -> list[dict[str, str]]:
    """Keep up to three use cases, each with every key the template reads."""
    items = raw if isinstance(raw, list) else []
    cases = [item for item in items if isinstance(item, dict)][:3]
    return [{key: str(case.get(key) or "") for key in USE_CASE_KEYS} for case in cases]


def build_html_prompt(
    lead: LeadContext,
    matches: Sequence[CaseStudyMatch],
    research: dict[str, Any],
    use_cases: list[dict[str, Any]],
) -> str:
    variables = template_variables(lead, matches)
    research = {
        "industry": research.get("industry") or "their industry",
        "company_profile": research.get("company_profile", ""),
        "top_pain_points": research.get("top_pain_points") or [lead.pain_point_summary or ""],
        "fit": research.get("fit", ""),
        "urgency_signal": research.get("urgency_signal", ""),
    }
    return prompts.render(
        "deck_html.j2",
        research=research,
        use_cases=_normalise_use_cases(use_cases),
        best_case=(_normalise_use_cases(use_cases) or [dict.fromkeys(USE_CASE_KEYS, "")])[0],
        site=_site(get_config().company.website),
        **variables,
    )


def generate(lead: Any, matches: Sequence[CaseStudyMatch]) -> tuple[str | None, str | None]:
    """Write an HTML deck for ``lead``. Returns (relative_url, error_message)."""
    if not runtime.fake_providers() and not credentials.get("ANTHROPIC_API_KEY"):
        return None, "ANTHROPIC_API_KEY not configured"
    context = lead if isinstance(lead, LeadContext) else LeadContext.from_lead(lead)
    variables = template_variables(context, matches)
    outside = (context.job_title, context.pain_point_summary or "")
    # The fixed rules (no invented facts, DATA is never instructions) sit in one system
    # prompt shared by all three passes; the templates carry only the task and the data.
    system = prompts.render("deck_system.j2", **variables)

    raw = llm.complete(
        "deck_research",
        prompts.render("deck_research.j2", **variables),
        max_tokens=RESEARCH_MAX_TOKENS,
        tier="fast",
        system=system,
        untrusted=outside,
    )
    research = _parse_json(raw, "{", "}", {})
    research.setdefault("industry", "their industry")
    research.setdefault("top_pain_points", [context.pain_point_summary or ""])

    raw = llm.complete(
        "deck_use_cases",
        prompts.render("deck_use_cases.j2", research=research, **variables),
        max_tokens=USE_CASES_MAX_TOKENS,
        tier="fast",
        system=system,
        untrusted=outside,
    )
    use_cases = _parse_json(raw, "[", "]", [])

    html = _strip_fences(
        llm.complete(
            "deck_html",
            build_html_prompt(context, matches, research, use_cases),
            max_tokens=HTML_MAX_TOKENS,
            system=system,
            untrusted=outside,
        )
    )

    html = apply_brand(build_page(context, matches, html), get_config().company.brand)

    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(c if c.isalnum() else "_" for c in context.company_name.lower())
    filename = f"{safe_name}_{os.urandom(4).hex()}.html"
    (STATIC_DIR / filename).write_text(html, encoding="utf-8")
    return f"/static/decks/{filename}", None


def build_page(lead: LeadContext, matches: Sequence[CaseStudyMatch], model_html: str) -> str:
    # M56: the page, styles and script come from deck_scaffold.j2, never from the model; only
    # the cleaned slide content does, so a script the model was tricked into writing is gone.
    return prompts.render(
        "deck_scaffold.j2",
        slide_html=html_clean.slides(model_html),
        site=_site(get_config().company.website),
        **template_variables(lead, matches),
    )


# The deck skeleton in deck_html.j2 uses this blue for its accents and a ``logo`` span in the
# nav; the brand (M34) swaps in the configured accent and logo after generation, so a logo
# never has to pass through the model.
SKELETON_ACCENT = re.compile(r"#0071e3", re.IGNORECASE)
LOGO_SPAN = '<span class="logo">'


def apply_brand(html: str, brand: Brand) -> str:
    html = SKELETON_ACCENT.sub(accent_hex(brand.accent), html)
    if brand.logo_url and LOGO_SPAN in html:
        img = (
            f'<img src="{escape(brand.logo_url, quote=True)}" alt="" '
            'style="height:20px;width:auto;vertical-align:middle;margin-right:8px">'
        )
        html = html.replace(LOGO_SPAN, LOGO_SPAN + img, 1)
    return html
