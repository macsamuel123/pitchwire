"""Lead deduplication key: normalised company name plus job URL (M12)."""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_LEGAL_SUFFIXES = frozenset(
    {"inc", "incorporated", "ltd", "limited", "llc", "corp", "corporation", "co"}
)
_TRACKING_PREFIXES = ("utm_",)


def normalise_company(name: str) -> str:
    """Lower case, punctuation removed, trailing legal suffixes dropped: "Acme, Inc." -> "acme"."""
    words = re.sub(r"[^a-z0-9]+", " ", name.lower()).split()
    while words and words[-1] in _LEGAL_SUFFIXES:
        words.pop()
    return " ".join(words)


def normalise_url(url: str) -> str:
    """Lower-case scheme and host, no fragment, no trailing slash, no utm_* parameters."""
    url = url.strip()
    if not url:
        return ""
    parts = urlsplit(url)
    query = urlencode(
        [(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith(_TRACKING_PREFIXES)]
    )
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, query, "")).lower()


def lead_key(company: str, url: str | None) -> str | None:
    """The dedupe key, or None for a posting without a URL (those are never deduplicated)."""
    if not url or not url.strip():
        return None
    return f"{normalise_company(company)}|{normalise_url(url)}"[:512]
