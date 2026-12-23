"""Buying signals beyond job postings (M49).

A signal is one buying event at a company: a job posting, a funding round, a new leader, new
technology or company news. Each has a strength by kind (``signals.yaml`` ``buying_signals``)
that halves every ``half_life_days``; a company's signals add up to its warmth (capped at 100),
so a company that is hiring, just raised and has a new leader ranks above one with a posting.

Sources, all free or already connected, every call through ``paid_api`` (counted and capped):

- SEC EDGAR full-text search for Form D filings (US companies raising money). No key; the SEC
  asks for a descriptive User-Agent, taken from config. Pooled investment funds are dropped.
- SerpApi Google News for funding, leadership hires and company news; the fast model picks
  the company and the event out of each headline (text goes in as data).
- TheirStack company search for companies that recently started using a technology.

New signals land in the Signal Feed with status ``new``. A person adds one to the pipeline
(a lead is created or the company's existing lead is linked) or dismisses it. A source
without its key is skipped, never an error, and one failing source doesn't stop the others.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any
from xml.etree import ElementTree

from sqlalchemy import select
from sqlalchemy.orm import Session

import db as app_db
import models
from consultancy.loader import get_config
from consultancy.schema import BuyingSignals
from services import (
    budget,
    credentials,
    llm,
    noise_gate,
    paid_api,
    pipeline,
    prompts,
    signal_detector,
)
from services.dedupe import normalise_company

logger = logging.getLogger(__name__)

KINDS = (
    "job_posting",
    "funding",
    "leadership_hire",
    "tech_adoption",
    "company_news",
    "post_engagement",
)
ENGAGER_SOURCE = "engagers"
MAX_ENGAGER_ROWS = 2_000
NEWS_KINDS = ("funding", "leadership_hire", "company_news")
NEW, IN_PIPELINE, DISMISSED = "new", "in_pipeline", "dismissed"
STATUSES = (NEW, IN_PIPELINE, DISMISSED)

EFTS_URL = "https://efts.sec.gov/LATEST/search-index"
SEC_ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}"
SERPAPI_URL = "https://serpapi.com/search.json"
THEIRSTACK_COMPANIES_URL = "https://api.theirstack.com/v1/companies/search"
EXCLUDED_FORM_D_INDUSTRIES = ("Pooled Investment Fund", "REITS and Finance", "Investing")
EXTRACT_MAX_TOKENS = 1_500


class SignalNotFound(LookupError):
    pass


def settings() -> BuyingSignals:
    return get_config().signals.buying_signals


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def decayed(
    strength: int, occurred_at: datetime, half_life_days: int, now: datetime | None = None
) -> int:
    """The weight of a signal today: it halves every ``half_life_days``."""
    days = max(0.0, ((now or utcnow()) - _aware(occurred_at)).total_seconds() / 86_400)
    return round(strength * 0.5 ** (days / half_life_days))


@dataclass
class Event:
    company: str
    kind: str
    headline: str
    summary: str
    source: str
    url: str | None
    occurred_at: datetime
    domain: str | None = None
    ref: str = ""  # what makes it unique within its source (an accession number, a link)
    person_name: str | None = None  # post engagement: who engaged
    person_title: str | None = None
    person_url: str | None = None


@dataclass
class Cycle:
    found: int = 0
    new: int = 0
    skipped_sources: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


# ── Storing ──────────────────────────────────────────────────────────────────


def _lead_ids_by_company(db: Session) -> dict[str, int]:
    rows = db.execute(
        select(models.Lead.id, models.Lead.company_name).order_by(models.Lead.id)
    ).all()
    found: dict[str, int] = {}
    for lead_id, name in rows:
        found.setdefault(normalise_company(name), lead_id)
    return found


def record(
    db: Session, event: Event, leads: dict[str, int] | None = None
) -> models.CompanySignal | None:
    """Store one event unless it's already stored. Returns the new row, or None for a repeat."""
    company = event.company.strip()
    key = normalise_company(company)
    if not company or not key or event.kind not in KINDS:
        return None
    cfg = settings()
    dedupe = f"{event.kind}:{key}:{event.source}:{event.ref or event.url or event.headline}"[:512]
    exists = db.execute(
        select(models.CompanySignal.id).where(models.CompanySignal.dedupe_key == dedupe)
    ).first()
    if exists:
        return None
    lead_id = (leads if leads is not None else _lead_ids_by_company(db)).get(key)
    row = models.CompanySignal(
        company_name=company[:255],
        company_key=key[:255],
        company_domain=(event.domain or None) and event.domain[:255],
        kind=event.kind,
        headline=event.headline.strip()[:300] or company[:300],
        summary=event.summary.strip()[:2_000],
        source=event.source,
        url=(event.url or None) and event.url[:512],
        occurred_at=_aware(event.occurred_at),
        person_name=(event.person_name or None) and event.person_name.strip()[:255],
        person_title=(event.person_title or None) and event.person_title.strip()[:255],
        person_url=(event.person_url or None) and event.person_url.strip()[:512],
        strength=cfg.kind(event.kind).strength,
        dedupe_key=dedupe,
        status=IN_PIPELINE if lead_id else NEW,
        lead_id=lead_id,
        created_at=utcnow(),
    )
    db.add(row)
    db.commit()
    return row


def record_job_posting(db: Session, lead: models.Lead) -> None:
    """A new job-posting lead is a signal too, and adopts the company's earlier signals."""
    if not settings().enabled:
        return
    key = normalise_company(lead.company_name)
    record(
        db,
        Event(
            company=lead.company_name,
            kind="job_posting",
            headline=f"Hiring: {lead.job_title}",
            summary=(lead.raw_jd or "")[:280],
            source=lead.source,
            url=lead.job_url,
            occurred_at=lead.created_at or utcnow(),
            domain=lead.company_domain,
            ref=lead.dedupe_key or str(lead.id),
        ),
        {key: lead.id},
    )
    _adopt(db, key, lead.id)


def _adopt(db: Session, company_key: str, lead_id: int) -> None:
    for row in db.scalars(
        select(models.CompanySignal).where(
            models.CompanySignal.company_key == company_key,
            models.CompanySignal.lead_id.is_(None),
        )
    ):
        row.lead_id = lead_id
        if row.status == NEW:
            row.status = IN_PIPELINE
    db.commit()


# ── Warmth and reading ───────────────────────────────────────────────────────


@dataclass
class Warmth:
    warmth: int
    count: int
    kinds: list[str]


def warmth_for(db: Session, company_keys: set[str]) -> dict[str, Warmth]:
    """Warmth of each company from all its signals (dismissed ones included: dismissing hides
    the item from the feed, it doesn't make the event untrue)."""
    if not company_keys:
        return {}
    half_life = settings().half_life_days
    now = utcnow()
    out: dict[str, Warmth] = {}
    rows = db.scalars(
        select(models.CompanySignal).where(models.CompanySignal.company_key.in_(company_keys))
    )
    for row in rows:
        w = out.setdefault(row.company_key, Warmth(0, 0, []))
        w.warmth += decayed(row.strength, row.occurred_at, half_life, now)
        w.count += 1
        if row.kind not in w.kinds:
            w.kinds.append(row.kind)
    for w in out.values():
        w.warmth = min(100, w.warmth)
    return out


def describe(db: Session, rows: list[models.CompanySignal]) -> list[dict[str, Any]]:
    half_life = settings().half_life_days
    now = utcnow()
    warmths = warmth_for(db, {r.company_key for r in rows})
    return [
        {
            "id": r.id,
            "company_name": r.company_name,
            "company_domain": r.company_domain,
            "kind": r.kind,
            "headline": r.headline,
            "summary": r.summary,
            "source": r.source,
            "url": r.url,
            "occurred_at": _aware(r.occurred_at).isoformat(),
            "strength": r.strength,
            "weight_now": decayed(r.strength, r.occurred_at, half_life, now),
            "lead_id": r.lead_id,
            "status": r.status,
            "company_warmth": warmths.get(r.company_key, Warmth(0, 0, [])).warmth,
            "person_name": r.person_name,
            "person_title": r.person_title,
            "person_url": r.person_url,
        }
        for r in rows
    ]


def feed(
    db: Session, kind: str | None, status: str | None, limit: int
) -> list[models.CompanySignal]:
    q = select(models.CompanySignal)
    if kind:
        q = q.where(models.CompanySignal.kind == kind)
    if status:
        q = q.where(models.CompanySignal.status == status)
    q = q.order_by(models.CompanySignal.occurred_at.desc(), models.CompanySignal.id.desc())
    return list(db.scalars(q.limit(limit)))


def for_lead(db: Session, lead: models.Lead) -> list[models.CompanySignal]:
    key = normalise_company(lead.company_name)
    return list(
        db.scalars(
            select(models.CompanySignal)
            .where(
                (models.CompanySignal.lead_id == lead.id)
                | (models.CompanySignal.company_key == key)
            )
            .order_by(models.CompanySignal.occurred_at.desc(), models.CompanySignal.id.desc())
        )
    )


def get(db: Session, signal_id: int) -> models.CompanySignal:
    row = db.get(models.CompanySignal, signal_id)
    if row is None:
        raise SignalNotFound(f"No signal {signal_id}")
    return row


def dismiss(db: Session, signal_id: int) -> models.CompanySignal:
    row = get(db, signal_id)
    if row.status == NEW:
        row.status = DISMISSED
        db.commit()
    return row


@dataclass
class Added:
    signal: models.CompanySignal
    lead_id: int | None
    created: bool
    gated_reason: str | None = None


def add_to_pipeline(db: Session, signal_id: int) -> Added:
    """Turn a signal's company into a lead, or link the lead it already has. A new lead goes
    through the noise gate first; the rest of the pipeline runs afterwards (``run_new_lead``)."""
    row = get(db, signal_id)
    existing = _lead_ids_by_company(db).get(row.company_key)
    if existing:
        _adopt(db, row.company_key, existing)
        lead_row = db.get(models.Lead, existing)
        if lead_row is not None and _take_engager_as_contact(db, lead_row):
            db.commit()
        db.refresh(row)
        return Added(row, existing, created=False)
    cfg = get_config().signals
    evidence = _evidence(db, row.company_key)
    posting = noise_gate.Posting(
        company=row.company_name,
        title=row.headline,
        description=evidence,
        url=row.url or "",
        domain=row.company_domain or "",
    )
    decision = noise_gate.run(db, posting, cfg)
    if decision.gated:
        return Added(row, None, created=False, gated_reason=decision.reason)
    lead = models.Lead(
        company_name=row.company_name,
        job_title=row.headline[:255],
        job_url=row.url,
        source=row.kind,
        raw_jd=evidence,
        tech_stack=[],
        signal_category=None,
        company_domain=row.company_domain,
        dedupe_key=f"signal:{row.company_key}"[:512],
        status="DRAFT",
    )
    lead.signal_category = signal_detector.classify(f"{row.headline} {evidence}", cfg)
    _take_engager_as_contact(db, lead, row.company_key)
    db.add(lead)
    db.commit()
    pipeline.init_stages(db, lead, done=("search", "noise_gate"))
    _adopt(db, row.company_key, lead.id)
    db.refresh(row)
    return Added(row, lead.id, created=True)


def latest_engager(db: Session, company_key: str) -> models.CompanySignal | None:
    """The newest person from this company who engaged with a post, if any."""
    return db.scalars(
        select(models.CompanySignal)
        .where(models.CompanySignal.company_key == company_key)
        .where(models.CompanySignal.kind == "post_engagement")
        .where(models.CompanySignal.person_name.is_not(None))
        .order_by(models.CompanySignal.occurred_at.desc(), models.CompanySignal.id.desc())
        .limit(1)
    ).first()


def _take_engager_as_contact(
    db: Session, lead: models.Lead, company_key: str | None = None
) -> bool:
    """A lead with no contact yet takes the person who engaged. True when it changed."""
    if lead.contact_name:
        return False
    person = latest_engager(db, company_key or normalise_company(lead.company_name))
    if person is None:
        return False
    lead.contact_name = person.person_name
    lead.contact_title = person.person_title
    return True


# ── Post engagers (M51) ──────────────────────────────────────────────────────

ENGAGER_COLUMNS: dict[str, tuple[str, ...]] = {
    "name": (
        "name", "full name", "fullname", "person", "person name", "profile name",
        "engager name", "author name", "profile full name", "person full name",
    ),
    "first": ("first name", "firstname", "profile first name", "person first name"),
    "last": ("last name", "lastname", "profile last name", "person last name"),
    "title": (
        "headline", "title", "job title", "position", "occupation", "profile headline",
        "profile title", "person headline", "person title", "current title",
    ),
    "company": (
        "company", "company name", "companyname", "organization", "organisation",
        "current company", "organization name", "profile company", "profile company name",
        "person company", "person company name",
    ),
    "url": (
        "profile url", "profileurl", "linkedin url", "linkedin profile", "linkedin",
        "profile", "url", "profile link", "linkedin profile url", "profile linkedin url",
        "person linkedin url", "person url",
    ),
    "action": (
        "engagement", "engagement type", "reaction", "reaction type", "action", "type",
        "activity", "interaction", "interaction type",
    ),
    "date": ("date", "engaged at", "timestamp", "created at", "reacted at", "commented at"),
    "post": ("post url", "post link", "post", "post linkedin url", "content url"),
}  # fmt: skip
# Person fields may also be matched by the end of a nested key ("data profile full name"),
# but never inside a company object.
_PERSON_FIELDS = ("name", "first", "last", "title", "url")


def _norm(key: str) -> str:
    return " ".join(re.sub(r"[_\-.]+", " ", key.strip().lower()).split())


@dataclass
class EngagerImport:
    rows: int = 0
    added: int = 0
    duplicates: int = 0
    skipped: int = 0
    skipped_reasons: list[str] = field(default_factory=list)

    def skip(self, reason: str) -> None:
        self.skipped += 1
        if len(self.skipped_reasons) < 20:
            self.skipped_reasons.append(reason)


def _verb(action: str) -> str:
    low = action.lower()
    if "comment" in low:
        return "commented on"
    if "repost" in low or "share" in low:
        return "reposted"
    return "liked"


def _pick(record: dict[str, str], field_name: str) -> str:
    aliases = ENGAGER_COLUMNS[field_name]
    for alias in aliases:
        value = record.get(alias)
        if value:
            return value
    if field_name in _PERSON_FIELDS:
        for key, value in record.items():
            if value and not key.startswith(("company", "organization", "organisation")):
                if any(key.endswith(" " + a) for a in aliases if " " in a or a == "headline"):
                    return value
    return ""


def flatten(item: Any, prefix: str = "") -> dict[str, str]:
    """A JSON object as normalised keys: ``{"profile": {"full_name": "A"}}`` gives
    ``{"profile full name": "A"}``. Lists keep their first item."""
    out: dict[str, str] = {}
    if isinstance(item, dict):
        for key, value in item.items():
            out.update(flatten(value, f"{prefix} {_norm(str(key))}".strip()))
    elif isinstance(item, list):
        if item:
            out.update(flatten(item[0], prefix))
    elif item is not None and prefix:
        out[prefix] = str(item).strip()
    return out


def import_engager_records(
    db: Session, records: list[dict[str, str]], post_url: str | None = None, first_row: int = 2
) -> EngagerImport:
    """Each record (normalised keys) with a name and a company becomes a post-engagement signal.
    Repeats are counted, not stored twice; rows without a name or company are skipped."""
    result = EngagerImport()
    leads = _lead_ids_by_company(db)
    default_post = (post_url or "").strip() or None
    for number, item in enumerate(records, start=first_row):
        if result.rows >= MAX_ENGAGER_ROWS:
            result.skip(f"row {number} and after: more than {MAX_ENGAGER_ROWS} rows")
            break
        result.rows += 1
        name = _pick(item, "name") or " ".join(
            p for p in (_pick(item, "first"), _pick(item, "last")) if p
        )
        company = _pick(item, "company")
        if not name:
            result.skip(f"row {number}: no name")
            continue
        if not company:
            result.skip(f"row {number}: no company")
            continue
        url = _pick(item, "url")
        if url and not url.lower().startswith(("http://", "https://")):
            url = ""
        given = _pick(item, "post")
        post = given if given.lower().startswith(("http://", "https://")) else default_post
        title = _pick(item, "title")
        date = _pick(item, "date")
        event = Event(
            company=company,
            kind="post_engagement",
            headline=f"{name} {_verb(_pick(item, 'action'))} your post",
            summary=f"{title}." if title else "",
            source=ENGAGER_SOURCE,
            url=post,
            occurred_at=_parse_date(date[:19] if "T" in date else date[:10]) if date else utcnow(),
            ref=f"{url or name.lower()}|{post or ''}",
            person_name=name,
            person_title=title or None,
            person_url=url or None,
        )
        if record(db, event, leads) is not None:
            result.added += 1
        elif normalise_company(company):
            result.duplicates += 1
        else:
            result.skip(f"row {number}: company name unusable")
    return result


def import_engagers(db: Session, text: str, post_url: str | None = None) -> EngagerImport:
    """People who engaged with a post, from a pasted CSV with a header row (a Trigify export or
    any list with name and company columns). Each becomes a post-engagement signal."""
    try:
        dialect = csv.Sniffer().sniff(text[:4_096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel  # type: ignore[assignment]
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")), dialect=dialect)
    headers = {_norm(h or "") for h in (reader.fieldnames or [])}
    has = {k: any(a in headers for a in v) for k, v in ENGAGER_COLUMNS.items()}
    if not has["name"] and not has["first"]:
        raise ValueError("The list needs a header row with a name column")
    if not has["company"]:
        raise ValueError("The list needs a header row with a company column")
    records = [
        {_norm(k or ""): str(v or "").strip() for k, v in row.items() if k} for row in reader
    ]
    return import_engager_records(db, records, post_url)


def engager_records_from_json(payload: Any) -> list[dict[str, str]]:
    """Records from a webhook body: one object, a list of objects, or a list under a key such
    as ``data``, ``engagers``, ``engagements``, ``results`` or ``items``."""
    items: Any = payload
    if isinstance(payload, dict):
        for key in ("data", "engagers", "engagements", "results", "items", "records", "leads"):
            if isinstance(payload.get(key), list):
                items = payload[key]
                break
        else:
            items = [payload]
    if not isinstance(items, list):
        raise ValueError("Send a JSON object or a list of objects")
    return [flatten(item) for item in items if isinstance(item, dict)]


def _evidence(db: Session, company_key: str) -> str:
    rows = db.scalars(
        select(models.CompanySignal)
        .where(models.CompanySignal.company_key == company_key)
        .order_by(models.CompanySignal.occurred_at.desc())
    )
    lines = ["Buying signals:"]
    for r in rows:
        day = _aware(r.occurred_at).date().isoformat()
        lines.append(f"- {day} ({r.kind.replace('_', ' ')}): {r.headline}. {r.summary}".strip())
    return "\n".join(lines)


async def run_new_lead(lead_id: int) -> None:
    """The rest of the pipeline for a lead made from a signal (contact, scoring, draft)."""
    db = app_db.SessionLocal()
    try:
        lead = db.get(models.Lead, lead_id)
        if lead is not None:
            await pipeline.run_pipeline(db, lead)
    finally:
        db.close()


# ── Sources ──────────────────────────────────────────────────────────────────


def _parse_date(value: str) -> datetime:
    value = (value or "").strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y, %I:%M %p, %z UTC", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            parsed = datetime.strptime(value, fmt)
            return _aware(parsed)
        except ValueError:
            continue
    try:
        return _aware(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        return utcnow()


def _clean_sec_name(display: str) -> str:
    name = re.sub(r"\s*\(CIK [^)]*\)", "", display)
    name = re.sub(r"\s*\([A-Z.\-, ]{1,20}\)\s*$", "", name)  # trailing ticker list
    return name.strip()


async def fetch_form_d(cfg: BuyingSignals) -> list[Event]:
    """US companies that filed a Form D (raising money) in the last ``max_age_days``."""
    if not cfg.form_d_keywords:
        return []
    headers = {"User-Agent": cfg.sec_user_agent, "Accept-Encoding": "gzip, deflate"}
    end = date.today()
    start = end - timedelta(days=cfg.max_age_days)
    query = " OR ".join(f'"{k}"' for k in cfg.form_d_keywords)
    resp = await paid_api.request(
        "sec_edgar",
        paid_api.SEARCH,
        "GET",
        EFTS_URL,
        params={"q": query, "forms": "D", "startdt": start.isoformat(), "enddt": end.isoformat()},
        headers=headers,
        timeout=30,
    )
    resp.raise_for_status()
    events: list[Event] = []
    for hit in (resp.json().get("hits") or {}).get("hits", [])[: cfg.max_items_per_source]:
        src = hit.get("_source") or {}
        names = src.get("display_names") or []
        ciks = src.get("ciks") or []
        adsh = src.get("adsh") or ""
        if not names or not ciks or not adsh:
            continue
        cik = str(int(ciks[0]))
        folder = adsh.replace("-", "")
        amount, industry = await _form_d_details(cik, folder, headers)
        if industry and any(industry.startswith(x) for x in EXCLUDED_FORM_D_INDUSTRIES):
            continue
        raised = f"${amount:,.0f}" if amount else "an undisclosed amount"
        events.append(
            Event(
                company=_clean_sec_name(names[0]),
                kind="funding",
                headline=f"Filed to raise {raised} (SEC Form D)",
                summary=f"Form D filed {src.get('file_date', '')}"
                + (f"; industry: {industry}" if industry else "")
                + ".",
                source="sec_edgar",
                url=SEC_ARCHIVE.format(cik=cik, folder=folder) + f"/{adsh}-index.htm",
                occurred_at=_parse_date(src.get("file_date", "")),
                ref=adsh,
            )
        )
    return events


async def _form_d_details(cik: str, folder: str, headers: dict[str, str]) -> tuple[float, str]:
    """Offering amount and industry from the filing's primary document (best effort)."""
    try:
        resp = await paid_api.request(
            "sec_edgar",
            paid_api.SEARCH,
            "GET",
            SEC_ARCHIVE.format(cik=cik, folder=folder) + "/primary_doc.xml",
            headers=headers,
            timeout=30,
        )
        resp.raise_for_status()
        root = ElementTree.fromstring(resp.text)
    except budget.BudgetExceeded:
        raise
    except Exception:  # a missing or odd document only loses the amount
        return 0.0, ""
    amount_text = root.findtext(".//totalOfferingAmount") or ""
    industry = root.findtext(".//industryGroupType") or ""
    try:
        amount = float(amount_text)
    except ValueError:
        amount = 0.0
    return amount, industry


async def fetch_news(cfg: BuyingSignals) -> list[Event]:
    """Headlines from Google News, turned into events by the fast model."""
    items: list[dict[str, Any]] = []
    for query in cfg.news_queries:
        resp = await paid_api.request(
            "serpapi",
            paid_api.SEARCH,
            "GET",
            SERPAPI_URL,
            params={"engine": "google_news", "q": query, "api_key": credentials.get("SERPAPI_KEY")},
            timeout=30,
        )
        resp.raise_for_status()
        for result in resp.json().get("news_results", []):
            for story in [result, *result.get("stories", [])]:
                if story.get("title") and story.get("link"):
                    items.append(story)
    seen: set[str] = set()
    unique = []
    for it in items:
        if it["link"] not in seen:
            seen.add(it["link"])
            unique.append(it)
    unique = unique[: cfg.max_items_per_source]
    if not unique:
        return []
    kinds = [k for k in NEWS_KINDS if cfg.kind(k).enabled]
    prompt = prompts.render(
        "signal_extract.j2",
        company=get_config().company,
        kinds=kinds,
        items=[
            {
                "n": i + 1,
                "title": it.get("title", ""),
                "snippet": it.get("snippet", ""),
                "source": (it.get("source") or {}).get("name", "")
                if isinstance(it.get("source"), dict)
                else str(it.get("source", "")),
            }
            for i, it in enumerate(unique)
        ],
    )
    raw = llm.complete("signal_extract", prompt, max_tokens=EXTRACT_MAX_TOKENS, tier="fast")
    events: list[Event] = []
    for found in _parse_events(raw):
        try:
            item = unique[int(found.get("n", 0)) - 1]
        except (ValueError, IndexError):
            continue
        kind = str(found.get("kind") or "")
        company = str(found.get("company") or "").strip()
        if kind not in kinds or not company:
            continue
        events.append(
            Event(
                company=company,
                kind=kind,
                headline=str(found.get("headline") or item.get("title", "")),
                summary=str(found.get("summary") or item.get("snippet", "")),
                source="serpapi_news",
                url=item.get("link"),
                occurred_at=_parse_date(item.get("iso_date") or item.get("date") or ""),
                ref=item.get("link", ""),
            )
        )
    return events


def _parse_events(raw: str) -> list[dict[str, Any]]:
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end == -1:
        return []
    try:
        data = json.loads(raw[start : end + 1])
    except ValueError:
        return []
    events = data.get("events") if isinstance(data, dict) else None
    return [e for e in events if isinstance(e, dict)] if isinstance(events, list) else []


def _slug(technology: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", technology.lower()).strip("-")


async def fetch_adoption(cfg: BuyingSignals) -> list[Event]:
    """Companies that started using one of the watched technologies recently (TheirStack)."""
    technologies = cfg.adoption_technologies or list(get_config().signals.technologies)
    if not technologies:
        return []
    since = (date.today() - timedelta(days=cfg.max_age_days)).isoformat()
    slugs = [_slug(t) for t in technologies]
    resp = await paid_api.request(
        "theirstack",
        paid_api.SEARCH,
        "POST",
        THEIRSTACK_COMPANIES_URL,
        json={
            "company_technology_slug_or": slugs,
            "expand_technology_slugs": slugs,
            "tech_filters": {"first_date_found_gte": since},
            "limit": cfg.max_items_per_source,
            "page": 0,
        },
        headers={
            "Authorization": f"Bearer {credentials.get('THEIRSTACK_KEY')}",
            "Content-Type": "application/json",
        },
        timeout=30,
    )
    resp.raise_for_status()
    names = {_slug(t): t for t in technologies}
    events: list[Event] = []
    for company in resp.json().get("data", []):
        for found in company.get("technologies_found") or []:
            tech = found.get("technology") or {}
            first = found.get("first_date_found") or ""
            if tech.get("slug") not in names or not first or first < since:
                continue
            label = tech.get("name") or names[tech["slug"]]
            events.append(
                Event(
                    company=company.get("name", ""),
                    kind="tech_adoption",
                    headline=f"Started using {label}",
                    summary=f"{label} first seen in their job postings on {first}.",
                    source="theirstack",
                    url=None,
                    occurred_at=_parse_date(first),
                    domain=company.get("domain") or None,
                    ref=f"{tech.get('slug')}:{first}",
                )
            )
    return events


@dataclass
class Source:
    key: str
    kinds: tuple[str, ...]
    fetch: Any

    def missing(self, cfg: BuyingSignals) -> str | None:
        if not any(cfg.kind(k).enabled for k in self.kinds):
            return "turned off"
        if self.key == "sec_edgar":
            if not cfg.form_d_keywords:
                return "no Form D keywords"
            if "@" not in cfg.sec_user_agent:
                return "sec_user_agent needs a contact email"
        if self.key == "serpapi_news":
            if not cfg.news_queries:
                return "no news queries"
            if not credentials.get("SERPAPI_KEY"):
                return "no SerpApi key"
        if self.key == "theirstack" and not credentials.get("THEIRSTACK_KEY"):
            return "no TheirStack key"
        return None


SOURCES = (
    Source("sec_edgar", ("funding",), fetch_form_d),
    Source("serpapi_news", NEWS_KINDS, fetch_news),
    Source("theirstack", ("tech_adoption",), fetch_adoption),
)


async def run_cycle() -> dict[str, Any]:
    """Check every source once and store what's new. Needs a budget run scope."""
    cfg = settings()
    result = Cycle()
    if not cfg.enabled:
        return {"found": 0, "new": 0, "leads_created": 0, "skipped_sources": ["all (turned off)"]}
    db = app_db.SessionLocal()
    try:
        for source in SOURCES:
            reason = source.missing(cfg)
            if reason:
                result.skipped_sources.append(f"{source.key} ({reason})")
                continue
            try:
                events = await source.fetch(cfg)
            except budget.BudgetExceeded:
                raise
            except Exception as exc:  # one failing source must not stop the others
                logger.warning("Signal source %s failed: %s", source.key, exc)
                result.errors.append(source.key)
                continue
            leads = _lead_ids_by_company(db)
            for event in events:
                if not cfg.kind(event.kind).enabled:
                    continue
                result.found += 1
                if record(db, event, leads) is not None:
                    result.new += 1
    finally:
        db.close()
    return {
        "found": result.found,
        "new": result.new,
        "leads_created": 0,
        "skipped_sources": result.skipped_sources + [f"{e} (failed)" for e in result.errors],
    }
