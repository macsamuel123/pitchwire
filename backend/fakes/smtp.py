"""A fake SMTP sender that records messages instead of sending them."""

from __future__ import annotations

from dataclasses import dataclass, field
from email.message import Message


@dataclass
class FakeSMTP:
    sent: list[dict[str, object]] = field(default_factory=list)
    # Tests set this to make the next send fail like a refused SMTP connection.
    fail_with: str | None = None

    def send(self, sender: str, recipients: list[str], message: Message) -> None:
        if self.fail_with is not None:
            error, self.fail_with = self.fail_with, None
            raise ConnectionRefusedError(error)
        self.sent.append(
            {
                "from": sender,
                "to": list(recipients),
                "subject": message["Subject"],
                "message": message.as_string(),
            }
        )


fake_smtp = FakeSMTP()
