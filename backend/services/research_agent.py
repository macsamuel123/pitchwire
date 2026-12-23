"""The account research agent (M23).

Before a pitch is written, an agent researches the company: in each step one LLM call either
calls one tool or returns the brief. Every claim in the brief must cite a page the agent
fetched in this run; anything else is dropped. A human approves the brief before the pitch
uses it.

The agent can only read:

- ``fetch_company_page``: an http(s) page on the lead's own domain, or a URL that
  ``search_web`` returned in this run. Localhost, private, link-local and other non-public
  addresses are refused, redirects are not followed, and the text is cut to 4,000 characters.
- ``search_web``: a web search through ``paid_api`` (enrichment allow-list and caps apply).
- ``company_postings``: this company's job postings already in the database.
- ``case_studies``: the consultancy's case studies from config.

Fetched text goes into the prompt as data between markers (INV-17); the agent has no tool
that sends, approves or changes a lead, so text that tries to steer it can't do anything.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import re
import socket
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urldefrag, urlparse

from bs4 import BeautifulSoup
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

import models
import runtime
from consultancy.loader import get_config
from services import budget, credentials, llm, paid_api, prompts, providers

logger = logging.getLogger(__name__)

PAGE_CHARS = 4_000
STEP_MAX_TOKENS = 700
SEARCH_URL = "https://serpapi.com/search.json"
SEARCH_RESULTS = 5
POSTINGS_LIMIT = 15
CLAIM_CHARS = 300
TEXT_CHARS = 600

TOOL_HELP = {
    "fetch_company_page": (
        "Read one web page on the company's website, or a page search_web found.",
        '{"url": "<https URL>"}',
    ),
    "search_web": ("Search the web; returns titles, links and snippets.", '{"query": "<words>"}'),
    "company_postings": ("This company's job postings we already have.", "{}"),
    "case_studies": ("Our case studies, with their ids.", "{}"),
}


class Refused(Exception):
    """A tool call the agent isn't allowed to make; reported back to it as a refusal."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def settings() -> Any:
    return get_config().signals.research


def enabled() -> bool:
    return bool(settings().enabled)


# ── URL safety ────────────────────────────────────────────────────────────────


def resolve(host: str) -> list[str]:
    """The addresses ``host`` resolves to. Replaced in tests (sockets are off there)."""
    return list({info[4][0] for info in socket.getaddrinfo(host, None)})


def _public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def normalise_url(url: str) -> str:
    """Compare URLs without their #fragment or a trailing slash."""
    return urldefrag(url.strip())[0].rstrip("/")


def check_url(url: str, domain: str | None, allowed: set[str]) -> str:
    """Return the URL if the agent may fetch it; raise Refused otherwise."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise Refused("only http(s) URLs can be fetched")
    host = parsed.hostname.lower()
    if parsed.username or parsed.password:
        raise Refused("URLs with credentials are refused")
    on_domain = bool(domain) and (host == domain or host.endswith(f".{domain}"))
    if not on_domain and normalise_url(url) not in allowed:
        raise Refused("only the company's own website or pages search_web found can be fetched")
    if host == "localhost" or host.endswith(".localhost") or host.endswith(".internal"):
        raise Refused("local addresses are refused")
    try:
        literal = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        literal = None
    if literal is not None:
        if not _public(str(literal)):
            raise Refused("non-public addresses are refused")
        return url
    if runtime.fake_providers():
        return url  # the fake web never reaches the network
    try:
        addresses = resolve(host)
    except OSError as exc:
        raise Refused(f"the host could not be resolved ({type(exc).__name__})") from exc
    if not addresses or not all(_public(a) for a in addresses):
        raise Refused("the host resolves to a non-public address")
    return url


def page_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" ")).strip()[:PAGE_CHARS]


# ── One run ───────────────────────────────────────────────────────────────────


@dataclass
class Run:
    db: Session
    lead: models.Lead
    tools: list[str]
    max_steps: int
    fetched: set[str] = field(default_factory=set)
    found_urls: set[str] = field(default_factory=set)
    results: list[dict[str, Any]] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)

    @property
    def domain(self) -> str | None:
        raw = (self.lead.company_domain or "").lower().strip()
        return raw.removeprefix("www.") or None

    def record(self, tool: str, argument: str, text: str, refused: bool = False) -> None:
        self.results.append({"tool": tool, "argument": argument, "text": text[:PAGE_CHARS]})
        self.steps.append(
            {
                "tool": tool,
                "argument": argument[:300],
                "result_chars": len(text),
                "refused": refused,
            }
        )

    # Tools ----------------------------------------------------------------

    async def fetch_company_page(self, args: dict[str, Any]) -> str:
        url = check_url(str(args.get("url", "")), self.domain, self.found_urls)
        try:
            response = await paid_api.request(
                "web",
                paid_api.ENRICH,
                "GET",
                url,
                timeout=15,
                follow_redirects=False,
                headers={"User-Agent": "Pitchwire research (+https://pitchwire.example)"},
            )
        except providers.ProviderNotAllowed as exc:
            raise Refused("reading web pages is not on the provider allow-list") from exc
        except budget.BudgetExceeded:
            raise
        except Exception as exc:  # network failures become a result the agent can see
            return f"Could not fetch the page ({type(exc).__name__})."
        if 300 <= response.status_code < 400:
            return f"The page redirects to {response.headers.get('location', 'an unknown URL')}."
        if response.status_code >= 400:
            return f"The page returned HTTP {response.status_code}."
        self.fetched.add(normalise_url(url))
        return page_text(response.text) or "(the page has no text)"

    async def search_web(self, args: dict[str, Any]) -> str:
        query = str(args.get("query", "")).strip()[:200]
        if not query:
            raise Refused("search_web needs a query")
        if not credentials.get("SERPAPI_KEY") and not runtime.fake_providers():
            raise Refused("web search is not configured")
        try:
            response = await paid_api.request(
                "serpapi",
                paid_api.ENRICH,
                "GET",
                SEARCH_URL,
                timeout=20,
                params={
                    "engine": "google",
                    "q": query,
                    "num": SEARCH_RESULTS,
                    "api_key": credentials.get("SERPAPI_KEY"),
                },
            )
        except providers.ProviderNotAllowed as exc:
            raise Refused("web search is not on the provider allow-list") from exc
        if response.status_code >= 400:
            return f"The search failed with HTTP {response.status_code}."
        try:
            organic = response.json().get("organic_results", [])[:SEARCH_RESULTS]
        except ValueError:
            return "The search returned something that isn't JSON."
        lines = []
        for item in organic:
            link = str(item.get("link", ""))
            if link.startswith(("http://", "https://")):
                self.found_urls.add(normalise_url(link))
            lines.append(f"- {item.get('title', '')} | {link} | {item.get('snippet', '')}")
        return "\n".join(lines) or "No results."

    async def company_postings(self, args: dict[str, Any]) -> str:
        conditions = [func.lower(models.Lead.company_name) == self.lead.company_name.lower()]
        if self.domain:
            conditions.append(func.lower(models.Lead.company_domain) == self.domain)
        rows = self.db.execute(
            select(models.Lead)
            .where(or_(*conditions))
            .order_by(models.Lead.created_at.desc())
            .limit(POSTINGS_LIMIT)
        ).scalars()
        lines = [
            f"- {r.job_title} ({r.created_at:%Y-%m-%d}, {r.source or 'unknown'})" for r in rows
        ]
        return "\n".join(lines) or "No postings."

    async def case_studies(self, args: dict[str, Any]) -> str:
        studies = get_config().case_studies
        return "\n".join(f"- {s.id}: {s.title} ({s.industry}). {s.outcome}" for s in studies)

    async def call(self, tool: str, args: dict[str, Any]) -> tuple[str, bool]:
        """(result text, refused)."""
        if tool not in TOOL_HELP or tool not in self.tools:
            logger.warning("Research agent asked for a tool it may not use: %r", tool)
            return f"Refused: {tool!r} is not one of your tools.", True
        try:
            return await getattr(self, tool)(args), False
        except Refused as exc:
            logger.info("Research tool %s refused: %s", tool, exc)
            return f"Refused: {exc}.", True

    # Prompts ----------------------------------------------------------------

    def system_prompt(self) -> str:
        config = get_config()
        tools = [
            {"name": t, "description": TOOL_HELP[t][0], "arguments": TOOL_HELP[t][1]}
            for t in self.tools
        ]
        return prompts.render(
            "research_system.j2", company=config.company, goal=settings().goal, tools=tools
        )

    def step_prompt(self, step: int) -> str:
        return prompts.render(
            "research_step.j2",
            lead=self.lead,
            website=f"https://{self.domain}" if self.domain else None,
            step=step,
            max_steps=self.max_steps,
            results=self.results,
        )


def parse_answer(answer: str) -> dict[str, Any] | None:
    match = re.search(r"\{.*\}", answer, re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def finalise(raw: Any, fetched: set[str]) -> dict[str, Any]:
    """Keep only claims citing a page fetched in this run and a case study that exists."""
    raw = raw if isinstance(raw, dict) else {}
    claims = []
    for claim in raw.get("claims") or []:
        if not isinstance(claim, dict):
            continue
        text = str(claim.get("text", "")).strip()[:CLAIM_CHARS]
        source = str(claim.get("source_url", "")).strip()
        if text and normalise_url(source) in fetched:
            claims.append({"text": text, "source_url": source})
    ids = {s.id for s in get_config().case_studies}
    case_study = raw.get("case_study_id")
    return {
        "summary": str(raw.get("summary", "")).strip()[:TEXT_CHARS],
        "angle": str(raw.get("angle", "")).strip()[:TEXT_CHARS],
        "claims": claims,
        "case_study_id": case_study if isinstance(case_study, str) and case_study in ids else None,
    }


def _spent(run_id: int, db: Session) -> int:
    return int(
        db.execute(
            select(func.coalesce(func.sum(models.LlmUsage.cost_micros), 0)).where(
                models.LlmUsage.run_id == run_id, models.LlmUsage.feature == "research"
            )
        ).scalar_one()
    )


async def run(db: Session, lead: models.Lead) -> models.ResearchBrief:
    """Research one lead and store a draft brief. Needs a budget run scope.

    A budget trip raises BudgetExceeded and stores nothing; there is no automatic retry.
    """
    config = settings()
    agent = Run(db=db, lead=lead, tools=list(config.tools), max_steps=config.max_steps)
    run_id = budget.current_run().run_id
    spent_before = _spent(run_id, db)
    system = agent.system_prompt()
    brief: dict[str, Any] | None = None
    for step in range(1, agent.max_steps + 1):
        db.commit()  # release the read transaction before the LLM call writes a usage row
        answer = llm.complete(
            "research",
            agent.step_prompt(step),
            system=system,
            max_tokens=STEP_MAX_TOKENS,
            tier="fast",
        )
        parsed = parse_answer(answer)
        if parsed is None:
            agent.record("invalid_answer", "", "Your answer was not valid JSON.", refused=True)
            continue
        if "brief" in parsed:
            brief = finalise(parsed["brief"], agent.fetched)
            break
        tool = str(parsed.get("tool", ""))
        raw_args = parsed.get("args")
        args: dict[str, Any] = raw_args if isinstance(raw_args, dict) else {}
        argument = str(args.get("url") or args.get("query") or "")
        text, refused = await agent.call(tool, args)
        agent.record(tool or "unknown", argument, text, refused=refused)

    partial = brief is None
    if brief is None:
        brief = finalise(
            {"summary": "The agent stopped at its step limit before finishing a brief."},
            agent.fetched,
        )
    row = models.ResearchBrief(
        lead_id=lead.id,
        status="draft",
        brief=brief,
        steps=agent.steps,
        partial=partial,
        cost_micros=_spent(run_id, db) - spent_before,
        created_at=_now(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


# ── Review ────────────────────────────────────────────────────────────────────


def latest(db: Session, lead_id: int) -> models.ResearchBrief | None:
    return (
        db.execute(
            select(models.ResearchBrief)
            .where(models.ResearchBrief.lead_id == lead_id)
            .order_by(models.ResearchBrief.id.desc())
        )
        .scalars()
        .first()
    )


def review(
    db: Session,
    row: models.ResearchBrief,
    status: str,
    removed_claims: list[int] | None = None,
    angle: str | None = None,
) -> models.ResearchBrief:
    """Approve (with edits) or reject a draft brief. Only a draft can be reviewed."""
    if row.status != "draft":
        raise ValueError(f"This brief is already {row.status}")
    if status == "approved":
        brief = dict(row.brief)
        removed = set(removed_claims or [])
        brief["claims"] = [c for i, c in enumerate(brief.get("claims", [])) if i not in removed]
        if angle is not None:
            brief["angle"] = angle.strip()[:TEXT_CHARS]
        row.brief = brief
    row.status = status
    row.reviewed_at = _now()
    db.commit()
    return row


def for_pitch(db: Session, lead_id: int) -> dict[str, Any] | None:
    """The brief the pitch may use: the latest one, if a human approved it."""
    row = latest(db, lead_id)
    if row is None or row.status != "approved":
        return None
    brief = dict(row.brief)
    ids = {s.id: s.title for s in get_config().case_studies}
    brief["case_study_title"] = ids.get(brief.get("case_study_id") or "")
    return brief


def as_dict(row: models.ResearchBrief) -> dict[str, Any]:
    titles = {s.id: s.title for s in get_config().case_studies}
    brief = row.brief or {}
    return {
        "id": row.id,
        "lead_id": row.lead_id,
        "status": row.status,
        "partial": row.partial,
        "summary": brief.get("summary", ""),
        "angle": brief.get("angle", ""),
        "claims": brief.get("claims", []),
        "case_study_id": brief.get("case_study_id"),
        "case_study_title": titles.get(brief.get("case_study_id") or ""),
        "steps": row.steps or [],
        "cost_micros": row.cost_micros,
        "created_at": row.created_at,
        "reviewed_at": row.reviewed_at,
    }
