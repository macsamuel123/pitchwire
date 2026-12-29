"""Domain errors shared across services. Routers map them to HTTP status codes."""


class ProviderError(Exception):
    """An external provider (LLM, job board, enrichment, SMTP) failed. Maps to HTTP 502."""


class ProviderUnavailable(ProviderError):
    """The provider can't be used at all right now: no key, a refused key, or no connection
    (M58). Every later call would fail the same way, so batch work (the eval) stops at the
    first one. A ProviderError, so everything that shows a failed step shows this one too."""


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


class UnsafeOutput(UnsafeInput):
    """A model's draft failed the output checks (M56): markup, a link or address that isn't
    ours, a number that isn't in what the model was given, or injection wording. Maps to 409
    like UnsafeInput; the draft is held for review on the Spend page and never stored."""

    def __init__(self, event_id: int, reasons: list[str]) -> None:
        self.event_id = event_id
        self.reasons = reasons
        ProviderError.__init__(
            self,
            "Held by the output check ("
            + ", ".join(reasons)
            + "). A person can review it on the Spend page.",
        )
