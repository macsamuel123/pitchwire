"""API keys and the mailbox, saved in Settings → Connections (M38).

Every key the app uses is read through ``get(name)``: a value saved in the dashboard wins,
otherwise the environment variable of the same name applies (so self-hosters can keep using
env vars). Saved values are encrypted at rest with ``SECRETS_KEY`` and never leave the server:
the dashboard only learns whether each field is set, and for passwords and keys its last four
characters.
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import logging
import os
import socket
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

import models
import runtime
import tenancy

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Field_:
    name: str  # the environment variable it overrides
    label: str
    secret: bool = True
    kind: str = "text"  # text | port | host | url


@dataclass(frozen=True)
class Connection:
    key: str
    label: str
    group: str  # ai | leads | contacts | mailbox | content | observability
    purpose: str
    fields: tuple[Field_, ...]
    required: bool = False
    testable: bool = False
    optional_fields: tuple[str, ...] = field(default_factory=tuple)


CATALOG: tuple[Connection, ...] = (
    Connection(
        "anthropic",
        "Anthropic (Claude)",
        "ai",
        "Scores leads, researches companies and drafts every pitch, follow-up and post.",
        (Field_("ANTHROPIC_API_KEY", "API key"),),
        required=True,
        testable=True,
    ),
    Connection(
        "openai",
        "OpenAI embeddings",
        "ai",
        "Optional: matches each lead to your closest case study. Without it, matching uses tags.",
        (Field_("OPENAI_API_KEY", "API key"),),
        testable=True,
    ),
    Connection(
        "adzuna",
        "Adzuna",
        "leads",
        "Job-board search for buying signals.",
        (Field_("ADZUNA_APP_ID", "App ID", secret=False), Field_("ADZUNA_APP_KEY", "App key")),
    ),
    Connection(
        "theirstack",
        "TheirStack",
        "leads",
        "Job postings filtered by the tools companies use.",
        (Field_("THEIRSTACK_KEY", "API key"),),
    ),
    Connection(
        "serpapi",
        "SerpApi",
        "leads",
        "Google Jobs search, and web search for research and content topics.",
        (Field_("SERPAPI_KEY", "API key"),),
    ),
    Connection(
        "jsearch",
        "JSearch (RapidAPI)",
        "leads",
        "Another job-board source.",
        (Field_("RAPIDAPI_KEY", "RapidAPI key"),),
    ),
    Connection(
        "hunter",
        "Hunter",
        "contacts",
        "Finds and verifies the right person's email.",
        (Field_("HUNTER_API_KEY", "API key"),),
    ),
    Connection(
        "apollo",
        "Apollo",
        "contacts",
        "Finds contacts by role.",
        (Field_("APOLLO_API_KEY", "API key"),),
    ),
    Connection(
        "mailbox",
        "Your mailbox",
        "mailbox",
        "Sends your emails from your own address (SMTP over SSL) and reads the replies (IMAP).",
        (
            Field_("SMTP_HOST", "SMTP server", secret=False, kind="host"),
            Field_("SMTP_PORT", "SMTP port", secret=False, kind="port"),
            Field_("SMTP_USER", "SMTP username", secret=False),
            Field_("SMTP_PASSWORD", "SMTP password (app password)"),
            Field_("IMAP_HOST", "IMAP server", secret=False, kind="host"),
            Field_("IMAP_PORT", "IMAP port", secret=False, kind="port"),
            Field_("IMAP_USER", "IMAP username", secret=False),
            Field_("IMAP_PASSWORD", "IMAP password (app password)"),
        ),
        required=True,
        testable=True,
        optional_fields=("IMAP_HOST", "IMAP_PORT", "IMAP_USER", "IMAP_PASSWORD"),
    ),
    Connection(
        "ayrshare",
        "Ayrshare",
        "content",
        "Posts approved social posts to your accounts.",
        (Field_("AYRSHARE_API_KEY", "API key"), Field_("AYRSHARE_PROFILE_KEY", "Profile key")),
        optional_fields=("AYRSHARE_PROFILE_KEY",),
    ),
    Connection(
        "upload_post",
        "Upload-Post",
        "content",
        "Posts approved social posts to your own LinkedIn profile or a company page. "
        "Used instead of Ayrshare when its key is set.",
        (
            Field_("UPLOAD_POST_API_KEY", "API key"),
            Field_("UPLOAD_POST_USER", "Profile name (as set up in Upload-Post)", secret=False),
            Field_(
                "UPLOAD_POST_LINKEDIN_PAGE_ID",
                "LinkedIn page ID (empty posts to your own profile)",
                secret=False,
            ),
        ),
        optional_fields=("UPLOAD_POST_LINKEDIN_PAGE_ID",),
    ),
    Connection(
        "elevenlabs",
        "ElevenLabs",
        "content",
        "Narration audio for approved video scripts.",
        (Field_("ELEVENLABS_API_KEY", "API key"),),
    ),
    Connection(
        "publish",
        "Your site's database",
        "content",
        "Publishes approved blog posts to your website's Postgres table.",
        (Field_("PUBLISH_DATABASE_URL", "Postgres URL", kind="url"),),
    ),
    Connection(
        "langfuse",
        "Langfuse",
        "observability",
        "Optional tracing of every AI call.",
        (
            Field_("LANGFUSE_PUBLIC_KEY", "Public key", secret=False),
            Field_("LANGFUSE_SECRET_KEY", "Secret key"),
            Field_("LANGFUSE_HOST", "Host", secret=False, kind="url"),
        ),
        optional_fields=("LANGFUSE_HOST",),
    ),
)

BY_KEY = {c.key: c for c in CATALOG}
FIELD_NAMES = {f.name for c in CATALOG for f in c.fields}

# Saved values per workspace (M40), decrypted, loaded on first use and refreshed on every save.
_saved: dict[int, dict[str, str]] = {}


class CredentialsError(Exception):
    """A saved value is invalid, or saving isn't possible; the message says why."""


class UnknownConnection(Exception):
    pass


# ── reading ───────────────────────────────────────────────────────────────────


def _for_workspace() -> dict[str, str]:
    workspace_id = tenancy.current()
    if workspace_id not in _saved:
        import db as app_db

        with app_db.SessionLocal() as session:
            load(session)
    return _saved.get(workspace_id, {})


def _env(name: str) -> str:
    """Env vars are the deployment's own keys: only workspace 1 (self-hosting) falls back to
    them. Every other workspace brings its own (M40)."""
    if tenancy.current() != tenancy.DEFAULT_WORKSPACE:
        return ""
    return os.environ.get(name, "").strip()


def get(name: str) -> str:
    """The value for an env-var name: saved in this workspace's Settings first, then (for
    workspace 1 only) the environment."""
    saved = _for_workspace()
    if name in saved:
        return saved[name]
    return _env(name)


def source(name: str) -> str:
    if name in _for_workspace():
        return "saved"
    return "server" if _env(name) else "none"


def configured(connection: Connection) -> bool:
    return all(get(f.name) for f in connection.fields if f.name not in connection.optional_fields)


# ── encryption ────────────────────────────────────────────────────────────────


def _fernet() -> Fernet:
    key = os.environ.get("SECRETS_KEY", "").strip()
    if key:
        try:
            return Fernet(key.encode())
        except ValueError as exc:
            raise CredentialsError(
                "SECRETS_KEY isn't a valid key. Make one with: python -c "
                '"from cryptography.fernet import Fernet; '
                'print(Fernet.generate_key().decode())"'
            ) from exc
    if runtime.environment() == "prod":
        raise CredentialsError(
            "Set SECRETS_KEY on the server before saving keys in Settings "
            "(keys in env vars still work)."
        )
    # Dev and tests: a key derived from the API token, so saved values survive restarts locally.
    seed = os.environ.get("API_TOKEN", "pitchwire-dev").encode()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(seed).digest()))


def _encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def _decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


# ── storage ───────────────────────────────────────────────────────────────────


def load(db: Session) -> None:
    """Load the current workspace's saved values. A database without the table yet has
    nothing saved."""
    workspace_id = tenancy.current()
    try:
        rows = db.query(models.Credential).all()
    except (OperationalError, ProgrammingError):
        db.rollback()
        logger.warning("credentials table is missing; run the migrations to save keys in Settings")
        _saved[workspace_id] = {}
        return
    values: dict[str, str] = {}
    for row in rows:
        try:
            values[row.name] = _decrypt(row.value_encrypted)
        except (InvalidToken, CredentialsError):
            logger.error(
                "Saved value for %s can't be decrypted (was SECRETS_KEY changed?)", row.name
            )
    _saved[workspace_id] = values
    _after_change()


def reset_memory() -> None:
    """Forget loaded values for every workspace; they are read again on next use."""
    _saved.clear()
    _after_change()


def _after_change() -> None:
    # Clients that cached a key are rebuilt with the new one on next use.
    from services import llm

    llm.reset_clients()


def save(db: Session, key: str, values: dict[str, Any]) -> None:
    """Save some fields of one connection. A field set to "" is forgotten (the env var applies
    again); a field left out is unchanged. Raises CredentialsError or UnknownConnection."""
    connection = BY_KEY.get(key)
    if connection is None:
        raise UnknownConnection(key)
    names = {f.name: f for f in connection.fields}
    unknown = sorted(set(values) - set(names))
    if unknown:
        raise CredentialsError(f"{key}: unknown fields {', '.join(unknown)}")
    cleaned: dict[str, str] = {}
    for name, raw in values.items():
        value = str(raw if raw is not None else "").strip()
        if value:
            _validate(names[name], value)
        cleaned[name] = value
    now = datetime.now(timezone.utc)
    for name, value in cleaned.items():
        row = db.get(models.Credential, (tenancy.current(), name))
        if not value:
            if row is not None:
                db.delete(row)
            continue
        if row is None:
            db.add(models.Credential(name=name, value_encrypted=_encrypt(value), updated_at=now))
        else:
            row.value_encrypted = _encrypt(value)
            row.updated_at = now
    db.commit()
    load(db)


def remove(db: Session, key: str) -> None:
    connection = BY_KEY.get(key)
    if connection is None:
        raise UnknownConnection(key)
    save(db, key, {f.name: "" for f in connection.fields})


# ── validation ────────────────────────────────────────────────────────────────


def resolve(host: str) -> list[str]:
    """The addresses ``host`` resolves to. Replaced in tests (sockets are off there)."""
    return list({info[4][0] for info in socket.getaddrinfo(host, None)})


def _public_host(host: str) -> bool:
    """Refuse servers on private, local or link-local addresses: a saved mailbox or database
    must never point the server at its own network."""
    try:
        addresses = [str(ipaddress.ip_address(host.strip("[]")))]
    except ValueError:
        try:
            addresses = resolve(host)
        except OSError:
            return False
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            return False
    return bool(addresses)


def _validate(f: Field_, value: str) -> None:
    if len(value) > 2000:
        raise CredentialsError(f"{f.label}: too long")
    if f.kind == "port":
        if not value.isdigit() or not 1 <= int(value) <= 65535:
            raise CredentialsError(f"{f.label}: a port is a number from 1 to 65535")
        return
    host = ""
    if f.kind == "host":
        host = value
        if "/" in value or " " in value:
            raise CredentialsError(f"{f.label}: just the server name, like smtp.example.com")
    elif f.kind == "url":
        from urllib.parse import urlparse

        parsed = urlparse(value)
        if parsed.scheme not in ("https", "postgres", "postgresql") or not parsed.hostname:
            raise CredentialsError(f"{f.label}: use an https:// or postgres:// address")
        host = parsed.hostname
    if host and not runtime.fake_providers() and not _public_host(host):
        raise CredentialsError(f"{f.label}: {host} isn't a public server")


# ── the view the dashboard reads ──────────────────────────────────────────────


def _preview(f: Field_, value: str) -> str:
    if not value:
        return ""
    if not f.secret:
        return value
    return "••••" + value[-4:] if len(value) > 8 else "••••"


def view() -> list[dict[str, Any]]:
    return [
        {
            "key": c.key,
            "label": c.label,
            "group": c.group,
            "purpose": c.purpose,
            "required": c.required,
            "testable": c.testable,
            "configured": configured(c),
            "fields": [
                {
                    "name": f.name,
                    "label": f.label,
                    "secret": f.secret,
                    "kind": f.kind,
                    "optional": f.name in c.optional_fields,
                    "source": source(f.name),
                    "preview": _preview(f, get(f.name)),
                }
                for f in c.fields
            ],
        }
        for c in CATALOG
    ]
