"""Leads from a CSV list instead of a job board (M20).

Each row is a company (``company_name``, ``company_domain``) with an optional contact. A row is
rejected with a reason when a required field is missing or malformed, or when the company is
excluded, a competitor or blacklisted. A company already in the database, or earlier in the same
file, is skipped as a duplicate: the domain identifies it. The rest become DRAFT leads with
``source="import"``; the pipeline (scoring, contact, pitch) then runs for them in the background.
"""

from __future__ import annotations

import csv
import io
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

import db as app_db
import models
from services import budget, dedupe, llm, noise_gate, pipeline, signal_detector
from services.contact_finder import country_code
from services.email_verifier import EMAIL_RE

logger = logging.getLogger(__name__)

RUN_NAME = "api:leads_import"
SOURCE = "import"
JOB_TITLE = "Imported lead"
MAX_ROWS = 500
MAX_BYTES = 1_000_000
REQUIRED = ("company_name", "company_domain")
OPTIONAL = ("contact_name", "contact_email", "contact_title", "country", "notes")

_DOMAIN_RE = re.compile(r"^(?!-)[a-z0-9-]{1,63}(\.[a-z0-9-]{1,63})+$")


class LeadImportError(ValueError):
    """The file as a whole can't be imported (too big, no header, missing columns): 422."""


@dataclass
class ImportResult:
    created: int = 0
    skipped_duplicates: int = 0
    rejected: list[dict[str, Any]] = field(default_factory=list)
    lead_ids: list[int] = field(default_factory=list)

    def reject(self, row: int, reason: str) -> None:
        self.rejected.append({"row": row, "reason": reason})


def _now() -> datetime:
    return datetime.now(timezone.utc)


def normalise_domain(value: str) -> str:
    """ "https://www.Acme.example/about" -> "acme.example"; "" when nothing is left."""
    host = value.strip().lower()
    host = re.sub(r"^[a-z]+://", "", host)
    host = host.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0].split(":", 1)[0]
    return host.removeprefix("www.").strip(".")


def read_rows(content: bytes) -> list[dict[str, str]]:
    """Parse the upload into rows keyed by lower-case column name."""
    if len(content) > MAX_BYTES:
        raise LeadImportError(f"The file is over {MAX_BYTES // 1000} KB")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise LeadImportError("The file is not UTF-8 text") from exc
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise LeadImportError("The file has no header row")
    columns = [(name or "").strip().lower() for name in reader.fieldnames]
    missing = [c for c in REQUIRED if c not in columns]
    if missing:
        raise LeadImportError(f"Missing column(s): {', '.join(missing)}")
    rows = []
    for raw in reader:
        row = {
            (key or "").strip().lower(): (value or "").strip()
            for key, value in raw.items()
            if isinstance(value, str)
        }
        if not any(row.values()):
            continue  # blank line
        rows.append(row)
        if len(rows) > MAX_ROWS:
            raise LeadImportError(f"At most {MAX_ROWS} rows per file")
    return rows


def _known_domains(db: Session) -> set[str]:
    domains = db.execute(
        select(models.Lead.company_domain).where(models.Lead.company_domain.is_not(None))
    ).scalars()
    return {normalise_domain(d) for d in domains if d}


def _gate(db: Session, company: str, domain: str, notes: str) -> str | None:
    """The reason the noise gate keeps this company out, or None."""
    decision = noise_gate.exclusion(company)
    if decision.gated:
        return decision.reason
    entry = noise_gate.blacklist_entry(
        db, noise_gate.Posting(company=company, title="", description=notes, domain=domain)
    )
    if entry is not None:
        return f"Matched blacklist {entry.type or 'company'}: '{entry.name}'"
    return None


def _create(db: Session, row: dict[str, str], company: str, domain: str) -> models.Lead:
    notes = row.get("notes", "")
    lead = models.Lead(
        company_name=company[:255],
        job_title=JOB_TITLE,
        job_url=None,
        source=SOURCE,
        raw_jd=notes or None,
        pain_point_summary=notes[:500] or None,  # the operator's notes reach the pitch
        company_domain=domain,
        dedupe_key=dedupe.lead_key(company, f"https://{domain}"),
        signal_category=signal_detector.classify(f"{company} {notes}"),
        status=models.LeadStatus.DRAFT,
        contact_name=row.get("contact_name") or None,
        contact_email=(row.get("contact_email") or "").lower() or None,
        contact_title=row.get("contact_title") or None,
    )
    db.add(lead)
    db.flush()
    if lead.contact_email or lead.contact_name:
        first, _, last = (lead.contact_name or "").partition(" ")
        db.add(
            models.ContactIntel(
                lead_id=lead.id,
                source=SOURCE,
                first_name=first or None,
                last_name=last or None,
                email=lead.contact_email,
                title=lead.contact_title,
                country=country_code(row.get("country")),
                enriched_at=_now(),
            )
        )
    return lead


def import_rows(db: Session, rows: list[dict[str, str]]) -> ImportResult:
    """Create a lead per good row. Line numbers in reasons count the header as line 1."""
    result = ImportResult()
    seen = _known_domains(db)
    for index, row in enumerate(rows):
        line = index + 2
        company = row.get("company_name", "")
        raw_domain = row.get("company_domain", "")
        domain = normalise_domain(raw_domain)
        email = row.get("contact_email", "")
        if not company:
            result.reject(line, "company_name is required")
            continue
        if not raw_domain:
            result.reject(line, "company_domain is required")
            continue
        if not _DOMAIN_RE.match(domain):
            result.reject(line, f"Not a domain: {raw_domain}")
            continue
        if email and not EMAIL_RE.match(email):
            result.reject(line, f"Not an email address: {email}")
            continue
        if domain in seen:
            result.skipped_duplicates += 1
            continue
        reason = _gate(db, company, domain, row.get("notes", ""))
        if reason:
            result.reject(line, reason)
            continue
        seen.add(domain)
        result.lead_ids.append(_create(db, row, company, domain).id)
        result.created += 1
    db.commit()
    for lead_id in result.lead_ids:
        created = db.get(models.Lead, lead_id)
        assert created is not None
        pipeline.init_stages(db, created, done=("noise_gate",))
        pipeline.set_stage(db, lead_id, "search", "skipped", "Imported from a CSV")
    return result


async def run_pipelines(run_id: int, lead_ids: list[int]) -> None:
    """Background task: scoring, contact and pitch for each imported lead, in one run."""
    db = app_db.SessionLocal()
    try:
        with budget.run_scope(RUN_NAME, run_id=run_id):
            for lead_id in lead_ids:
                lead = db.get(models.Lead, lead_id)
                if lead is not None:
                    await pipeline.run_pipeline(db, lead)
    except budget.BudgetExceeded as exc:
        logger.error("Import run %s stopped: %s", run_id, exc)
    except Exception:
        logger.exception("Import run %s failed", run_id)
    finally:
        db.close()
        llm.flush()
