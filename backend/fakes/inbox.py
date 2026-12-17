"""A fake mailbox: tests (and FAKE_PROVIDERS runs) put raw RFC 822 messages in it."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid


@dataclass
class FakeInbox:
    messages: list[bytes] = field(default_factory=list)

    def add(self, raw: bytes) -> None:
        self.messages.append(raw)

    def reply(
        self,
        *,
        from_email: str,
        body: str,
        subject: str = "Re: Hello",
        in_reply_to: str | None = None,
        headers: dict[str, str] | None = None,
        message_id: str | None = None,
    ) -> str:
        """Add a plain reply and return its Message-ID."""
        message = EmailMessage()
        message["From"] = from_email
        message["To"] = "outreach@harborline.example"
        message["Subject"] = subject
        message["Date"] = format_datetime(datetime.now(timezone.utc))
        message["Message-ID"] = message_id or make_msgid(domain="sender.example")
        if in_reply_to:
            message["In-Reply-To"] = in_reply_to
            message["References"] = in_reply_to
        for key, value in (headers or {}).items():
            message[key] = value
        message.set_content(body)
        self.add(bytes(message))
        return str(message["Message-ID"])

    def bounce(self, *, failed: str, original_message_id: str) -> str:
        """Add a delivery status notification for ``failed``."""
        message_id = make_msgid(domain="mail.example")
        raw = (
            "From: Mail Delivery System <mailer-daemon@mail.example>\r\n"
            "To: outreach@harborline.example\r\n"
            "Subject: Undelivered Mail Returned to Sender\r\n"
            f"Date: {format_datetime(datetime.now(timezone.utc))}\r\n"
            f"Message-ID: {message_id}\r\n"
            "MIME-Version: 1.0\r\n"
            'Content-Type: multipart/report; report-type=delivery-status; boundary="B"\r\n'
            "\r\n--B\r\nContent-Type: text/plain\r\n\r\nThe mailbox does not exist.\r\n"
            "--B\r\nContent-Type: message/delivery-status\r\n\r\n"
            "Reporting-MTA: dns; mail.example\r\n\r\n"
            f"Final-Recipient: rfc822; {failed}\r\nAction: failed\r\nStatus: 5.1.1\r\n"
            "--B\r\nContent-Type: text/rfc822-headers\r\n\r\n"
            f"Message-ID: {original_message_id}\r\nSubject: Hello\r\n"
            "--B--\r\n"
        )
        self.add(raw.encode())
        return message_id

    def clear(self) -> None:
        self.messages.clear()


fake_inbox = FakeInbox()
