"""Pitch emails, written by the LLM from backend/prompts/pitch*.j2 and the consultancy config."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from consultancy.loader import get_config
from services import llm, output_check, prompts

PITCH_MAX_TOKENS = 400

CTA_TYPES = ("dashboard_demo", "strategy_call")  # wording lives in prompts/pitch.j2


@dataclass(frozen=True)
class CaseStudyMatch:
    """A case study matched to a lead. M10 builds these from case_studies.json."""

    title: str
    summary: str = ""
    outcome: str = ""
    url: str = ""


@dataclass(frozen=True)
class LeadContext:
    """The lead and job fields the prompts may use."""

    company_name: str
    job_title: str
    pain_point_summary: str | None = None
    contact_name: str | None = None
    tech_stack: list[str] = field(default_factory=list)

    @classmethod
    def from_lead(cls, lead: Any) -> LeadContext:
        imported = getattr(lead, "source", None) == "import"  # a CSV row has no job posting
        return cls(
            company_name=lead.company_name,
            job_title="" if imported else (lead.job_title or ""),
            pain_point_summary=lead.pain_point_summary,
            contact_name=lead.contact_name,
            tech_stack=list(lead.tech_stack or []),
        )


def template_variables(
    lead: LeadContext,
    matches: Sequence[CaseStudyMatch],
    research: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The variables every pitch and deck template receives: company, lead, job, case_studies,
    and account_research (an approved brief, or None)."""
    return {
        "account_research": research,
        "company": get_config().company,
        "lead": {
            "company_name": lead.company_name,
            "pain_point_summary": lead.pain_point_summary,
            "contact_name": lead.contact_name,
        },
        "job": {"title": lead.job_title, "tech_stack": lead.tech_stack},
        "case_studies": list(matches),
    }


def build_prompts(
    lead: LeadContext,
    matches: Sequence[CaseStudyMatch],
    cta_type: str = "dashboard_demo",
    research: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Return (system, user) prompts for a pitch."""
    variables = template_variables(lead, matches, research)
    cta = cta_type if cta_type in CTA_TYPES else CTA_TYPES[0]
    return (
        prompts.render("pitch_system.j2", **variables),
        prompts.render("pitch.j2", cta_type=cta, **variables),
    )


def generate(
    lead: Any,
    matches: Sequence[CaseStudyMatch],
    cta_type: str = "dashboard_demo",
    research: dict[str, Any] | None = None,
) -> str:
    """Write a pitch email for ``lead`` (a Lead row or LeadContext) using the matched work and,
    if a human approved one, the research brief."""
    context = lead if isinstance(lead, LeadContext) else LeadContext.from_lead(lead)
    system, user = build_prompts(context, matches, cta_type, research)
    text = llm.complete(
        "pitch",
        user,
        max_tokens=PITCH_MAX_TOKENS,
        system=system,
        # The research brief was written by a model from web pages, so it is screened again
        # here even though a person approved it (M56).
        untrusted=(
            context.job_title,
            context.pain_point_summary or "",
            *research_texts(research),
        ),
    )
    return output_check.enforce(
        "pitch",
        text,
        sources=f"{system}\n{user}",
        extra_urls=[c.get("source_url", "") for c in (research or {}).get("claims", [])],
    )


def research_texts(research: dict[str, Any] | None) -> list[str]:
    """The model-written parts of an approved research brief."""
    if not research:
        return []
    claims = [str(c.get("text", "")) for c in research.get("claims", []) if isinstance(c, dict)]
    return [str(research.get("summary", "")), str(research.get("angle", "")), *claims]
