"""Domain errors shared across services. Routers map them to HTTP status codes."""


class ProviderError(Exception):
    """An external provider (LLM, job board, enrichment, SMTP) failed. Maps to HTTP 502."""


class UnsafeInput(ProviderError):
    """The security screen held untrusted text before it reached a model (M55). Maps to 409.
    A ProviderError, so every place that already shows a failed AI step shows this one too."""

    def __init__(self, event_id: int, reasons: list[str]) -> None:
        self.event_id = event_id
        self.reasons = reasons
        super().__init__(
            "Held by the security screen ("
            + ", ".join(reasons)
            + "). A person can review it on the Spend page."
        )


class IllegalTransition(Exception):
    """A lead status change the state machine doesn't allow. Maps to HTTP 409."""
