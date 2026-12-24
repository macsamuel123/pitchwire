"""Noise gate: keep recruiters, agencies, excluded companies and competitors out of the leads.

Every term comes from signals.yaml (``excluded_companies``, ``competitors`` and ``noise_gate``)
or the ``blacklist`` table; this module holds no niche or vendor content.

1. ``exclusion``: the consultancy's own excluded companies and its competitors.
2. ``regex_filter``: staffing agencies, recruiter terms, domain patterns and the blacklist.
3. ``llm_check``: when ``noise_gate.llm_layer.enabled``, one ``noise_gate`` LLM call rates how
   likely the posting is a direct employer; below ``min_confidence`` it is gated. A malformed
   reply or a provider error counts as low confidence and never raises.
"""

from __future__ import annotations

import fnmatch
import json
import logging
from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

import models
from consultancy.loader import get_config
from consultancy.schema import Signals
from services import llm, prompts
from services.dedupe import normalise_company
from services.errors import ProviderError

logger = logging.getLogger(__name__)

NOISE_GATE_MAX_TOKENS = 200
DESCRIPTION_CHARS = 3000


@dataclass(frozen=True)
class GateDecision:
    gated: bool
    code: str = ""  # e.g. staffing_agency, recruiter_term, competitor
    reason: str = ""

    @classmethod
    def passed(cls) -> GateDecision:
        return cls(False)


@dataclass(frozen=True)
class Posting:
    company: str
    title: str
    description: str
    url: str = ""
    domain: str = ""


def _names_match(company: str, term: str) -> bool:
    """Whole-word match on normalised names: "Example Staffing Ltd" matches "staffing"."""
    company_words, term_words = normalise_company(company), normalise_company(term)
    return bool(term_words) and f" {term_words} " in f" {company_words} "


def _domains(posting: Posting) -> list[str]:
    hosts = [posting.domain.lower().strip()]
    if posting.url:
        hosts.append((urlsplit(posting.url).hostname or "").lower())
    return [h.removeprefix("www.") for h in hosts if h]


def exclusion(company: str, signals: Signals | None = None) -> GateDecision:
    """The consultancy's own excluded companies and its competitors never become leads."""
    signals = signals or get_config().signals
    for name in signals.excluded_companies:
        if _names_match(company, name):
            return GateDecision(True, "excluded_company", f"Excluded company: '{name}'")
    for name in signals.competitors:
        if _names_match(company, name):
            return GateDecision(True, "competitor", f"Competitor: '{name}'")
    return GateDecision.passed()


def regex_filter(
    db: Session | None, posting: Posting, signals: Signals | None = None
) -> GateDecision:
    """Deterministic layer: staffing agencies, recruiter terms, domain patterns, blacklist."""
    gate = (signals or get_config().signals).noise_gate
    text = f"{posting.company} {posting.title} {posting.description}".lower()

    for agency in gate.staffing_agencies:
        if _names_match(posting.company, agency) or agency.lower() in text:
            return GateDecision(True, "staffing_agency", f"Matched staffing agency: '{agency}'")
    for term in gate.recruiter_terms:
        if term.lower() in text:
            return GateDecision(True, "recruiter_term", f"Matched recruiter term: '{term}'")
    for pattern in gate.domain_patterns:
        if any(fnmatch.fnmatch(host, pattern.lower()) for host in _domains(posting)):
            return GateDecision(True, "domain_pattern", f"Matched domain pattern: '{pattern}'")

    if db is not None:
        entry = blacklist_entry(db, posting)
        if entry is not None:
            kind = entry.type or "company"
            return GateDecision(True, "blacklist", f"Matched blacklist {kind}: '{entry.name}'")
    return GateDecision.passed()


def blacklist_entry(db: Session, posting: Posting) -> models.Blacklist | None:
    """The first blacklist row (company, keyword or domain) that matches the posting."""
    text = f"{posting.company} {posting.title} {posting.description}".lower()
    hosts = _domains(posting)
    for entry in db.execute(select(models.Blacklist).order_by(models.Blacklist.id)).scalars():
        kind = entry.type or "company"
        name = entry.name.lower()
        if kind == "company" and _names_match(posting.company, entry.name):
            return entry
        if kind == "keyword" and name in text:
            return entry
        if kind == "domain" and any(fnmatch.fnmatch(h, name) or h == name for h in hosts):
            return entry
    return None


def blacklist_match(db: Session, company: str, domain: str = "", url: str = "") -> str | None:
    """The blacklist entry a company matches, for flagging leads that already exist (M14-C10).

    Blacklisting never deletes or changes an existing lead; the operator decides what to do.
    """
    entry = blacklist_entry(
        db, Posting(company=company, title="", description="", url=url, domain=domain)
    )
    return entry.name if entry else None


def _parse_confidence(raw: str) -> tuple[float, str]:
    start, end = raw.find("{"), raw.rfind("}") + 1
    if start < 0 or end <= start:
        raise ValueError("reply contains no JSON object")
    data = json.loads(raw[start:end])
    if not isinstance(data, dict):
        raise ValueError("reply is not a JSON object")
    confidence = data.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        raise ValueError("reply has no numeric confidence")
    reason = data.get("reason")
    return min(1.0, max(0.0, float(confidence))), reason if isinstance(reason, str) else ""


def llm_check(posting: Posting, signals: Signals | None = None) -> GateDecision:
    """LLM layer. Needs a run scope. Gated when confidence < min_confidence."""
    config = get_config()
    signals = signals or config.signals
    layer = signals.noise_gate.llm_layer
    prompt = prompts.render(
        "noise_gate.j2",
        company=config.company,
        posting={
            "company": posting.company,
            "title": posting.title,
            "description": posting.description[:DESCRIPTION_CHARS],
        },
    )
    try:
        raw = llm.complete(
            "noise_gate",
            prompt,
            max_tokens=NOISE_GATE_MAX_TOKENS,
            tier="fast",
            untrusted=(posting.title, posting.description[:DESCRIPTION_CHARS]),
        )
        confidence, why = _parse_confidence(raw)
    except (ValueError, ProviderError) as exc:
        logger.warning("Noise-gate LLM reply unusable for %r: %s", posting.company, exc)
        return GateDecision(True, "llm_low_confidence", f"LLM reply unusable: {exc}")
    if confidence < layer.min_confidence:
        detail = f" ({why})" if why else ""
        return GateDecision(
            True,
            "llm_low_confidence",
            f"LLM confidence {confidence:.2f} below {layer.min_confidence:.2f}{detail}",
        )
    return GateDecision.passed()


def run(db: Session | None, posting: Posting, signals: Signals | None = None) -> GateDecision:
    """All layers in order; the first that gates wins."""
    signals = signals or get_config().signals
    for decision in (exclusion(posting.company, signals), regex_filter(db, posting, signals)):
        if decision.gated:
            return decision
    if signals.noise_gate.llm_layer.enabled:
        return llm_check(posting, signals)
    return GateDecision.passed()
