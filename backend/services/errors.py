"""Domain errors shared across services. Routers map them to HTTP status codes."""


class ProviderError(Exception):
    """An external provider (LLM, job board, enrichment, SMTP) failed. Maps to HTTP 502."""


class IllegalTransition(Exception):
    """A lead status change the state machine doesn't allow. Maps to HTTP 409."""
