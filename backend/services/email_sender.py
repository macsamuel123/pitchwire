import asyncio
import smtplib
import ssl
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import make_msgid, parseaddr
from pathlib import Path
from typing import Optional

import runtime
from fakes.smtp import fake_smtp
from services import credentials

DEFAULT_SMTP_HOST = "smtp.titan.email"
DEFAULT_SMTP_PORT = 465


def smtp_settings() -> tuple[str, int, str, str]:
    """Host, port, user and password, read on every send so a mailbox saved in Settings applies
    at once (M38)."""
    port = credentials.get("SMTP_PORT")
    return (
        credentials.get("SMTP_HOST") or DEFAULT_SMTP_HOST,
        int(port) if port.isdigit() else DEFAULT_SMTP_PORT,
        credentials.get("SMTP_USER"),
        credentials.get("SMTP_PASSWORD"),
    )


def check_login() -> tuple[bool, str]:
    """Settings → Connections → Test (M38): log in over SSL and log out, sending nothing."""
    if runtime.fake_providers():
        return True, "Signed in (fake providers)."
    host, port, user, password = smtp_settings()
    if not user or not password:
        return False, "Add the SMTP username and password first."
    try:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(host, port, context=context, timeout=20) as server:
            server.login(user, password)
    except smtplib.SMTPAuthenticationError:
        return False, "The SMTP server refused the username or password. Use an app password."
    except (OSError, smtplib.SMTPException):
        return (
            False,
            f"Couldn't reach {host}:{port} over SSL. Check the server and port (usually 465).",
        )
    return True, "Signed in to the SMTP server."


def new_message_id(sender: str) -> str:
    """A Message-ID on the sender's domain. Stored, so follow-ups and replies can thread (M21)."""
    address = parseaddr(sender)[1] or sender
    domain = address.rsplit("@", 1)[-1] if "@" in address else "pitchwire.example"
    return make_msgid(domain=domain)


def _send_sync(
    to: str,
    subject: str,
    body: str,
    sender: str,
    attachment_path: Optional[str] = None,
    message_id: Optional[str] = None,
    in_reply_to: Optional[str] = None,
    references: Optional[list[str]] = None,
) -> tuple[bool, Optional[str]]:
    msg = MIMEMultipart("mixed")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to
    if message_id:
        msg["Message-ID"] = message_id
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
    if references:
        msg["References"] = " ".join(references)
    msg.attach(MIMEText(body, "plain"))

    if attachment_path and Path(attachment_path).exists():
        with open(attachment_path, "rb") as f:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(f.read())
        encoders.encode_base64(part)
        filename = Path(attachment_path).name
        part.add_header("Content-Disposition", f'attachment; filename="{filename}"')
        msg.attach(part)

    if runtime.fake_providers():
        fake_smtp.send(sender, [to], msg)
        return True, None

    context = ssl.create_default_context()
    host, port, user, password = smtp_settings()
    with smtplib.SMTP_SSL(host, port, context=context, timeout=30) as server:
        server.login(user, password)
        server.sendmail(sender, [to], msg.as_string())

    return True, None


async def send_email(
    to: str,
    subject: str,
    body: str,
    from_email: Optional[str] = None,
    attachment_path: Optional[str] = None,
    message_id: Optional[str] = None,
    in_reply_to: Optional[str] = None,
    references: Optional[list[str]] = None,
) -> tuple[bool, Optional[str]]:
    _, _, smtp_user, smtp_password = smtp_settings()
    sender = from_email or smtp_user or "sender@pitchwire.example"

    if not runtime.fake_providers() and (not smtp_user or not smtp_password):
        return False, "No mailbox connected: add it in Settings → Connections"

    try:
        await asyncio.to_thread(
            _send_sync,
            to,
            subject,
            body,
            sender,
            attachment_path,
            message_id,
            in_reply_to,
            references,
        )
        return True, None
    except smtplib.SMTPAuthenticationError:
        return False, "SMTP authentication failed — check credentials in .env"
    except smtplib.SMTPException as e:
        return False, f"SMTP error: {e}"
    except Exception as e:
        return False, f"Unexpected error: {e}"
