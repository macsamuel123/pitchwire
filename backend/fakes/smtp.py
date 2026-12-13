"""A fake SMTP sender that records messages instead of sending them."""

from __future__ import annotations

from dataclasses import dataclass, field
from email.message import Message


@dataclass
class FakeSMTP:
    sent: list[dict[str, object]] = field(default_factory=list)

    def send(self, sender: str, recipients: list[str], message: Message) -> None:
        self.sent.append(
            {
                "from": sender,
                "to": list(recipients),
                "subject": message["Subject"],
                "message": message.as_string(),
            }
        )


fake_smtp = FakeSMTP()
