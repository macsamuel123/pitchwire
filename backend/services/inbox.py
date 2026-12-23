"""Read new messages from the sending mailbox over IMAP (M22).

The only module that imports ``imaplib``. ``FAKE_PROVIDERS=true`` reads ``fakes/inbox.py``
instead. Messages are parsed into ``RawMessage``: who sent it, what it answers (In-Reply-To and
References), the reply text without the quoted thread, and, for a bounce (a delivery status
notification), the address that failed and the Message-ID of the email that bounced.
"""

from __future__ import annotations

import email
import hashlib
import imaplib
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.message import Message
from email.utils import parseaddr, parsedate_to_datetime

import runtime
from fakes.inbox import fake_inbox
from services import credentials

logger = logging.getLogger(__name__)

MAX_BODY_CHARS = 20_000
LOOKBACK_DAYS = 14
_MSGID = re.compile(r"<[^<>\s]+>")


@dataclass
class RawMessage:
    message_id: str
    from_email: str
    subject: str
    body: str  # the whole text part
    received_at: datetime
    in_reply_to: str | None = None
    references: list[str] = field(default_factory=list)
    auto_submitted: str | None = None  # "auto-replied" on out-of-office messages
    is_dsn: bool = False
    failed_recipient: str | None = None


def configured() -> bool:
    if runtime.fake_providers():
        return True
    return all(credentials.get(k) for k in ("IMAP_HOST", "IMAP_USER", "IMAP_PASSWORD"))


def _text(message: Message) -> str:
    """The first text/plain part, decoded."""
    for part in message.walk():
        if part.get_content_type() == "text/plain" and not part.get_filename():
            payload = part.get_payload(decode=True)
            if isinstance(payload, bytes):
                charset = part.get_content_charset() or "utf-8"
                return payload.decode(charset, errors="replace")
    return ""


def _dsn(message: Message) -> tuple[bool, str | None, list[str]]:
    """(is a bounce, the failed address, Message-IDs of the bounced email)."""
    is_dsn = message.get_content_type() == "multipart/report" and (
        message.get_param("report-type") == "delivery-status"
    )
    failed: str | None = None
    original_ids: list[str] = []
    for part in message.walk():
        kind = part.get_content_type()
        if kind == "message/delivery-status":
            is_dsn = True
            text = part.as_string()
            found = re.search(r"Final-Recipient:\s*[^;]*;\s*(\S+@\S+)", text, re.I)
            if found:
                failed = found.group(1).strip().strip("<>").lower()
        elif kind in ("message/rfc822", "text/rfc822-headers"):
            original_ids += _MSGID.findall(part.as_string())[:1]
    return is_dsn, failed, original_ids


def parse(raw: bytes) -> RawMessage:
    message = email.message_from_bytes(raw)
    message_id = (message.get("Message-ID") or "").strip()
    if not message_id:  # rare, but the row needs a stable key
        message_id = f"<sha256-{hashlib.sha256(raw).hexdigest()[:32]}@pitchwire.invalid>"
    try:
        received = parsedate_to_datetime(message.get("Date", ""))
        received = received if received.tzinfo else received.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        received = datetime.now(timezone.utc)
    is_dsn, failed, original_ids = _dsn(message)
    references = _MSGID.findall(message.get("References", "") or "")
    in_reply_to = (_MSGID.findall(message.get("In-Reply-To", "") or "") or [None])[0]
    return RawMessage(
        message_id=message_id[:512],
        from_email=parseaddr(message.get("From", ""))[1].lower(),
        subject=str(message.get("Subject", "") or "")[:512],
        body=_text(message)[:MAX_BODY_CHARS],
        received_at=received,
        in_reply_to=in_reply_to,
        references=references + original_ids,
        auto_submitted=(message.get("Auto-Submitted") or "").lower() or None,
        is_dsn=is_dsn,
        failed_recipient=failed,
    )


def recipients(raw: RawMessage) -> list[str]:
    """Addresses this message is about: the failed one for a bounce, else the sender."""
    return [raw.failed_recipient] if raw.failed_recipient else [raw.from_email]


def check_login() -> tuple[bool, str]:
    """Settings → Connections → Test (M38): log in to IMAP and log out, reading nothing."""
    if runtime.fake_providers():
        return True, "Signed in (fake providers)."
    if not configured():
        return True, "Replies aren't read until the IMAP server, username and password are added."
    host = credentials.get("IMAP_HOST")
    port = int(credentials.get("IMAP_PORT") or 993)
    try:
        with imaplib.IMAP4_SSL(host, port, timeout=20) as client:
            client.login(credentials.get("IMAP_USER"), credentials.get("IMAP_PASSWORD"))
    except imaplib.IMAP4.error:
        return False, "The IMAP server refused the username or password."
    except OSError:
        return (
            False,
            f"Couldn't reach {host}:{port} over SSL. Check the server and port (usually 993).",
        )
    return True, "Signed in to the IMAP server."


def fetch() -> list[RawMessage]:
    """Messages from the last LOOKBACK_DAYS. The caller skips ones it has already stored."""
    if runtime.fake_providers():
        return [parse(raw) for raw in fake_inbox.messages]
    if not configured():
        logger.info("IMAP is not configured; no replies are read")
        return []
    host = credentials.get("IMAP_HOST")
    port = int(credentials.get("IMAP_PORT") or 993)
    since = (datetime.now(timezone.utc) - timedelta(days=LOOKBACK_DAYS)).strftime("%d-%b-%Y")
    messages: list[RawMessage] = []
    with imaplib.IMAP4_SSL(host, port, timeout=30) as client:
        client.login(credentials.get("IMAP_USER"), credentials.get("IMAP_PASSWORD"))
        client.select("INBOX", readonly=True)
        status, data = client.search(None, "SINCE", since)
        if status != "OK":
            raise ConnectionError(f"IMAP search failed: {status}")
        for number in (data[0] or b"").split():
            status, parts = client.fetch(number.decode(), "(BODY.PEEK[])")
            for part in parts:
                if isinstance(part, tuple):
                    messages.append(parse(part[1]))
    return messages
