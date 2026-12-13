import asyncio
import os
import smtplib
import ssl
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Optional

import runtime
from fakes.smtp import fake_smtp

SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.titan.email")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "465"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")


def _send_sync(
    to: str,
    subject: str,
    body: str,
    sender: str,
    attachment_path: Optional[str] = None,
) -> tuple[bool, Optional[str]]:
    msg = MIMEMultipart("mixed")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to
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
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context, timeout=30) as server:
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(sender, [to], msg.as_string())

    return True, None


async def send_email(
    to: str,
    subject: str,
    body: str,
    from_email: Optional[str] = None,
    attachment_path: Optional[str] = None,
) -> tuple[bool, Optional[str]]:
    sender = from_email or SMTP_USER or "sender@pitchwire.example"

    if not runtime.fake_providers() and (not SMTP_USER or not SMTP_PASSWORD):
        return False, "SMTP_USER or SMTP_PASSWORD not configured in .env"

    try:
        await asyncio.to_thread(_send_sync, to, subject, body, sender, attachment_path)
        return True, None
    except smtplib.SMTPAuthenticationError:
        return False, "SMTP authentication failed — check credentials in .env"
    except smtplib.SMTPException as e:
        return False, f"SMTP error: {e}"
    except Exception as e:
        return False, f"Unexpected error: {e}"
