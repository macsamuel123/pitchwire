"""The compliance gate (INV-10, M15).

Before every send, the rules of the sender's region and of the recipient's region are checked
against the **final** message: the draft plus the rendered footer, exactly what SMTP would send.
Rules, regions and the footer come only from ``compliance.yaml``. An unknown or unmapped
recipient country means every configured region's rules apply.

Suppressed addresses are never sent to: on top of any configured ``suppression`` rule, a built-in
suppression check always runs.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

import models
import runtime
from consultancy.loader import ConfigError, ConsultancyConfig, get_config
from services import email_verifier, prompts

logger = logging.getLogger(__name__)

BUILTIN_SUPPRESSION = "builtin-suppression"
ALL_REGIONS = "ALL"
_DEV_SECRET = secrets.token_urlsafe(32)  # only with fakes; tokens die with the process


class ComplianceFailed(Exception):
    """A send was blocked by the compliance gate. Maps to HTTP 409."""

    def __init__(self, failed: list[RuleResult]) -> None:
        self.failed = failed
        super().__init__("; ".join(f"{r.rule_id}: {r.reason}" for r in failed))


@dataclass(frozen=True)
class FinalMessage:
    to: str
    subject: str
    body: str  # the draft plus the rendered footer
    footer: str
    unsubscribe_url: str
    # "Re: " when this is a follow-up in a thread we started (M21). The rule against deceptive
    # subjects ignores this prefix only: the system adds it, and the thread is real.
    reply_prefix: str = ""


@dataclass(frozen=True)
class RuleResult:
    rule_id: str
    region: str
    passed: bool
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "region": self.region,
            "passed": self.passed,
            "reason": self.reason,
        }


# ── Unsubscribe tokens ────────────────────────────────────────────────────────


def _secret() -> bytes:
    value = os.environ.get("UNSUBSCRIBE_SECRET", "").strip()
    if value:
        return value.encode()
    if runtime.fake_providers():
        return _DEV_SECRET.encode()
    raise ConfigError("UNSUBSCRIBE_SECRET is not set: unsubscribe links can't be signed")


def _base_url() -> str:
    value = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if value:
        return value
    if runtime.fake_providers():
        return "http://localhost:8000"
    raise ConfigError("PUBLIC_BASE_URL is not set: unsubscribe links need the public backend URL")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def unsubscribe_token(email: str) -> str:
    address = email.strip().lower().encode()
    signature = hmac.new(_secret(), address, hashlib.sha256).digest()
    return f"{_b64(address)}.{_b64(signature)}"


def verify_token(token: str) -> str | None:
    """The address a token was made for, or None if it is malformed or the signature is wrong."""
    try:
        encoded, signature = token.split(".", 1)
        address = _unb64(encoded)
        expected = hmac.new(_secret(), address, hashlib.sha256).digest()
        if hmac.compare_digest(expected, _unb64(signature)):
            return address.decode()
    except (ValueError, UnicodeDecodeError):
        return None
    return None


def unsubscribe_url(email: str) -> str:
    return f"{_base_url()}/unsubscribe?{urlencode({'token': unsubscribe_token(email)})}"


# ── Regions ───────────────────────────────────────────────────────────────────


def resolve_region(country: str | None, config: ConsultancyConfig | None = None) -> str | None:
    """A region key for a country: itself if it is a region, else its membership, else None."""
    config = config or get_config()
    if not country:
        return None
    return config.compliance.region_for(country.strip().upper())


def rules_for(
    sender_region: str | None,
    recipient_region: str | None,
    config: ConsultancyConfig | None = None,
) -> list[tuple[str, Any]]:
    """(region, rule) pairs: the union of both regions' rules; every region's when either is
    unknown (``unknown_region_policy: all_regions``)."""
    regions = (config or get_config()).compliance.regions
    if sender_region is None or recipient_region is None:
        keys = list(regions)
    else:
        keys = list(dict.fromkeys([sender_region, recipient_region]))
    return [(key, rule) for key in keys for rule in regions[key].rules]


# ── The final message ─────────────────────────────────────────────────────────


REPLY_PREFIX = "Re: "


def build_final_message(
    lead: models.Lead,
    to: str,
    subject: str,
    body: str,
    config: ConsultancyConfig | None = None,
    *,
    reply: bool = False,
) -> FinalMessage:
    """The draft plus the footer from ``footer_template`` with a signed unsubscribe link.

    ``reply``: a follow-up in an existing thread; ``subject`` is the thread's subject and the
    final subject gets the ``Re: `` prefix.
    """
    config = config or get_config()
    link = unsubscribe_url(to)
    footer = prompts.render_config_template(
        config.compliance.footer_template,
        company=config.company,
        unsubscribe_url=link,
        recipient={
            "email": to,
            "name": lead.contact_name or "",
            "company": lead.company_name,
        },
    )
    text = body.rstrip()
    prefix = REPLY_PREFIX if reply else ""
    return FinalMessage(
        to=to,
        subject=f"{prefix}{subject}",
        body=f"{text}\n\n--\n{footer}",
        footer=footer,
        unsubscribe_url=link,
        reply_prefix=prefix,
    )


# ── Rules ─────────────────────────────────────────────────────────────────────


def _suppressed(db: Session, email: str) -> models.Suppression | None:
    address = email.strip().lower()
    domain = address.rsplit("@", 1)[-1]
    return (
        db.execute(
            select(models.Suppression).where(
                or_(
                    func.lower(models.Suppression.email) == address,
                    func.lower(models.Suppression.domain) == domain,
                )
            )
        )
        .scalars()
        .first()
    )


def is_suppressed(db: Session, email: str) -> bool:
    """The address, or its whole domain, is on the suppression list."""
    return _suppressed(db, email) is not None


def _sent_today(db: Session) -> int:
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    query = select(func.count(models.Outreach.id)).where(
        models.Outreach.outreach_status == models.OutreachStatus.SENT,
        models.Outreach.sent_at >= start.replace(tzinfo=None),
    )
    return db.execute(query).scalar() or 0


def _evaluate(
    db: Session, rule: Any, message: FinalMessage, config: ConsultancyConfig
) -> tuple[bool, str]:
    body = message.body.lower()
    if rule.type == "require_sender_identity":
        sender = config.company
        missing = [
            what
            for what, value in (
                ("company name", sender.name),
                ("postal address", sender.sender.postal_address),
            )
            if value.lower() not in body
        ]
        if missing:
            return False, f"The message doesn't show the sender's {' and '.join(missing)}"
        return True, "Sender name and postal address are in the message"
    if rule.type == "require_unsubscribe_link":
        if message.unsubscribe_url.lower() in body:
            return True, "The unsubscribe link is in the message"
        return False, "The message has no working unsubscribe link"
    if rule.type == "require_footer_text":
        if rule.params.text.lower() in body:
            return True, f"Contains “{rule.params.text}”"
        return False, f"The message must contain “{rule.params.text}”"
    if rule.type == "suppression":
        hit = _suppressed(db, message.to)
        if hit is not None:
            return False, f"{message.to} is on the suppression list ({hit.source})"
        return True, "The recipient is not suppressed"
    if rule.type == "daily_send_cap":
        sent = _sent_today(db)
        limit = rule.params.max_per_day
        if sent >= limit:
            return False, f"{sent} emails already sent today; the cap is {limit}"
        return True, f"{sent} of {limit} sent today"
    if rule.type == "forbidden_phrases":
        subject = message.subject[len(message.reply_prefix) :]
        text = f"{subject}\n{message.body}".lower()
        found = [p for p in rule.params.phrases if p.lower() in text]
        if found:
            return False, "Forbidden phrase: " + ", ".join(f"“{p}”" for p in found)
        return True, "No forbidden phrases"
    if rule.type == "require_verified_email":
        row = email_verifier.latest(db, message.to)
        allow = list(rule.params.allow)
        if row is None:
            return False, f"{message.to} has never been verified"
        if not email_verifier.is_fresh(row):
            if row.status == "unknown":
                return False, f"{message.to} could not be verified (unknown)"
            return (
                False,
                f"{message.to} was last verified over {email_verifier.CACHE_DAYS} days ago",
            )
        if row.status not in allow:
            return (
                False,
                f"{message.to} is not verified ({row.status}); allowed: {', '.join(allow)}",
            )
        return True, f"{message.to} was verified ({row.status})"
    return False, f"Unknown rule type {rule.type!r}"  # unreachable: the schema validates types


def check(
    db: Session,
    message: FinalMessage,
    recipient_country: str | None,
    config: ConsultancyConfig | None = None,
) -> list[RuleResult]:
    """Every applicable rule against the final message, plus the built-in suppression check."""
    config = config or get_config()
    sender_region = resolve_region(config.company.region, config)
    recipient_region = resolve_region(recipient_country, config)
    results = [
        RuleResult(rule.id, region, *_evaluate(db, rule, message, config))
        for region, rule in rules_for(sender_region, recipient_region, config)
    ]
    hit = _suppressed(db, message.to)
    results.append(
        RuleResult(
            BUILTIN_SUPPRESSION,
            ALL_REGIONS,
            hit is None,
            "The recipient is not suppressed"
            if hit is None
            else f"{message.to} is suppressed and is never sent to",
        )
    )
    return results


def audit(
    db: Session, lead: models.Lead, results: list[RuleResult], outreach_id: int | None = None
) -> list[models.ComplianceAudit]:
    """One compliance_audit row per rule, and one lead_events row for the attempt. No commit."""
    now = datetime.now(timezone.utc)
    rows = [
        models.ComplianceAudit(
            lead_id=lead.id,
            rule_id=r.rule_id,
            region=r.region,
            passed=r.passed,
            reason=r.reason,
            checked_at=now,
            outreach_id=outreach_id,
        )
        for r in results
    ]
    db.add_all(rows)
    failed = [r.rule_id for r in results if not r.passed]
    db.add(
        models.LeadEvent(
            lead_id=lead.id,
            type="compliance_check",
            from_status=lead.status.value,
            to_status=lead.status.value,
            detail="passed" if not failed else "blocked by " + ", ".join(failed),
            created_at=now,
        )
    )
    return rows


def suppress(
    db: Session, email: str | None, domain: str | None, source: str, reason: str
) -> models.Suppression:
    """Add an address or domain to the suppression list (idempotent). Caller commits."""
    email = email.strip().lower() if email else None
    domain = domain.strip().lower() if domain else None
    existing = (
        db.execute(
            select(models.Suppression).where(
                models.Suppression.email == email, models.Suppression.domain == domain
            )
        )
        .scalars()
        .first()
    )
    if existing is not None:
        return existing
    row = models.Suppression(
        email=email,
        domain=domain,
        source=source,
        reason=reason,
        created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    return row
