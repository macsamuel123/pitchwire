"""Domain errors shared across services. Routers map them to HTTP status codes."""


class ProviderError(Exception):
    """An external provider (LLM, job board, enrichment, SMTP) failed. Maps to HTTP 502."""
