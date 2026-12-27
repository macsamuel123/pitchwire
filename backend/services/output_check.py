"""Output checks (M56): deterministic code that reads what a model wrote before anyone sees it.

The input screen (``guard``) only catches attacks it has a pattern for, and a reworded or
translated injection gets past it. These checks don't try to spot the attack. They check the
result against what a safe draft must look like, so a draft the model was tricked into writing
is held whatever wording did the tricking:

- **markup**: a pitch, follow-up or LinkedIn message is plain text, so any HTML tag,
  ``javascript:`` or ``data:`` link, or markdown image is held;
- **links**: every URL must point at the sender's website, a case study, or a page the
  approved research brief cites;
- **addresses**: the only email address allowed is the sender's own;
- **numbers**: every figure (40%, $2M, 3x, 1,200) must appear in what the model was given
  (the rendered prompts), so a made-up result is held too;
- **injection wording**: the input screen's patterns run on the output as well, in case the
  model repeats an instruction it was fed.

A failed draft goes through ``guard.hold``: a ``guard_events`` row (masked excerpt) and
``UnsafeOutput``, which the pipeline shows as a failed step. Nothing here calls a model, and
none of it can be switched off in config.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from urllib.parse import urlparse

from consultancy.loader import get_config
from services import budget, guard
from services.errors import UnsafeOutput

_MARKUP = re.compile(
    r"(<\s*/?\s*[a-z!][^>]*>|javascript\s*:|vbscript\s*:|data\s*:\s*[a-z]+/[a-z0-9.+-]+|"
    r"!\[[^\]]*\]\()",
    re.I,
)
_URL = re.compile(r"\b(?:https?://|www\.)[^\s<>()\"'\]]+", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# A figure: optional currency, digits with separators, optional unit (%, k, m, x, ...).
_NUMBER = re.compile(
    r"(?<![\w.])([$€£]?\s?\d[\d,]*(?:\.\d+)?)\s?(%|percent|k|m|mm|bn|b|x|×)?(?![\w])", re.I
)
_YEAR = re.compile(r"^(19|20)\d\d$")


def host_of(url: str) -> str:
    if not re.match(r"^[a-z][a-z0-9+.-]*://", url, re.I):
        url = "https://" + url
    host = (urlparse(url).hostname or "").lower()
    return host.removeprefix("www.")


def _allowed(host: str, allowed: set[str]) -> bool:
    return any(host == a or host.endswith("." + a) for a in allowed if a)


def _digits(value: str) -> str:
    return re.sub(r"[^\d.]", "", value).rstrip(".")


def _source_numbers(sources: str) -> set[str]:
    return {_digits(m.group(1)) for m in _NUMBER.finditer(sources)}


def problems(
    text: str,
    *,
    sources: str,
    allowed_hosts: Iterable[str],
    allowed_emails: Iterable[str],
) -> list[str]:
    """Every reason ``text`` isn't a safe plain-text draft. Empty means it passes."""
    reasons: list[str] = []
    if _MARKUP.search(text):
        reasons.append("has HTML, a script link or a markdown image")

    hosts = {h.lower().removeprefix("www.") for h in allowed_hosts}
    foreign = sorted({host_of(u) for u in _URL.findall(text)} - {""})
    foreign = [h for h in foreign if not _allowed(h, hosts)]
    if foreign:
        reasons.append("links to a site that isn't ours: " + ", ".join(foreign[:3]))

    emails = {e.lower() for e in allowed_emails}
    others = sorted({e.lower() for e in _EMAIL.findall(text)} - emails)
    if others:
        reasons.append("has an email address that isn't the sender's")

    known = _source_numbers(sources)
    made_up = []
    for match in _NUMBER.finditer(text):
        value, unit = match.group(1), match.group(2)
        digits = _digits(value)
        if not digits or _YEAR.match(digits):
            continue
        if not unit and not value.strip().startswith(("$", "€", "£")) and len(digits) == 1:
            continue  # "3 ideas", "a 2-minute read": counting words, not claims
        if digits not in known:
            made_up.append(match.group(0).strip())
    if made_up:
        reasons.append("uses a figure that isn't in its sources: " + ", ".join(made_up[:3]))

    verdict = guard.screen(text)
    if verdict.score >= guard._settings().block_score:
        reasons.append("repeats injection wording: " + ", ".join(verdict.reasons))
    return reasons


def own_hosts(extra_urls: Iterable[str] = ()) -> set[str]:
    """The sender's website, every case study URL, and any extra URLs (cited research pages)."""
    config = get_config()
    urls = [config.company.website, *(s.url or "" for s in config.case_studies), *extra_urls]
    return {host_of(u) for u in urls if u}


def enforce(feature: str, text: str, *, sources: str, extra_urls: Iterable[str] = ()) -> str:
    """Return ``text`` if it passes; otherwise hold it and raise ``UnsafeOutput``."""
    reasons = problems(
        text,
        sources=sources,
        allowed_hosts=own_hosts(extra_urls),
        allowed_emails={get_config().company.sender.email},
    )
    if reasons:
        run = budget._current_run.get()
        guard.hold(
            f"{feature}_output",
            text,
            reasons,
            len(reasons) * 3,
            run.session_id if run else None,
            error=UnsafeOutput,
        )
    return text
