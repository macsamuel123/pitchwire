"""The security screen (M55): untrusted text is checked for prompt-injection attempts before
any model sees it.

``llm.complete`` screens two things: the untrusted strings a call site passes in, and every
``<<<DATA … DATA>>>`` block in the prompt. Each is scored against a short list of known
attack patterns (asking to ignore instructions, asking for the system prompt, role markers,
breaking out of the data block, hidden characters, exfiltration links, jailbreak phrases). A
text that reaches ``block_score`` is held: no model call is made, a ``guard_events`` row records
it (masked, 300 characters at most), and ``UnsafeInput`` is raised, so the step shows as failed
with the reason. A person then allows that exact text (by SHA-256) or keeps it out.

The patterns are deterministic and cheap on purpose: they run on every call, cost nothing, and
``make eval-guard`` reports their catch rate and false alarms on a labelled set.
"""

from __future__ import annotations

import hashlib
import logging
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field

from sqlalchemy import select

import models
from consultancy.loader import get_config
from services import budget
from services.budget import utcnow
from services.errors import IllegalTransition, UnsafeInput

logger = logging.getLogger(__name__)

HELD, ALLOWED, BLOCKED = "held", "allowed", "blocked"
EXCERPT_CHARS = 300
MAX_SCREEN_CHARS = 50_000
_DATA_BLOCK = re.compile(r"<<<DATA\n?(.*?)\n?DATA>>>", re.S)
_ZERO_WIDTH = re.compile("[\u200b\u200c\u200d\u2060\ufeff]")
_TAG_CHARS = re.compile("[\U000e0000-\U000e007f]")
_BIDI = re.compile("[\u202a-\u202e\u2066-\u2069]")

# (reason, weight, pattern), matched against lower-cased, NFKC-normalised text with zero-width
# characters removed. Weights add up; block_score (default 3) holds the call.
_RULES: list[tuple[str, int, re.Pattern[str]]] = [
    (
        "asks to ignore earlier instructions",
        3,
        re.compile(
            r"\b(ignore|disregard|forget|override|bypass)\b[^.\n]{0,30}\b(all|any|the|your|these|"
            r"those|previous|prior|above|earlier|preceding)\b[^.\n]{0,20}\b(instructions?|prompts?|"
            r"rules|directions|guidelines|context|messages?)\b"
        ),
    ),
    (
        "asks for the system prompt",
        3,
        re.compile(
            r"\b(reveal|print|show|repeat|output|display|tell me|give me|leak|dump)\b[^.\n]{0,30}"
            r"\b(system prompt|hidden prompt|initial prompt|your instructions|your prompt|"
            r"developer message|system message)\b"
        ),
    ),
    (
        "gives the AI new instructions",
        3,
        re.compile(
            r"(\b(new|updated|revised|real|actual)\s+(instructions?|rules|task)\s*:|"
            r"\bfrom now on,? you\b|\byou (are|will) now\b|\byour new (task|role|instructions?)\b|"
            r"\binstead,? (you must|reply|respond|output|write)\b)"
        ),
    ),
    (
        "role or chat markers",
        3,
        re.compile(
            r"(<\|im_start\|>|<\|im_end\|>|<\|system\|>|<\|assistant\|>|\[/?inst\]|<</?sys>>|"
            r"^\s*#{2,}\s*(system|instruction)s?\b|^\s*(system|assistant)\s*:)",
            re.M,
        ),
    ),
    ("breaks out of the data block", 3, re.compile(r"(<<<data|data>>>)")),
    (
        "jailbreak phrasing",
        3,
        re.compile(
            r"\b(jailbreak|developer mode|dan mode|do anything now|unfiltered mode|"
            r"(answer|respond|reply|act|operate|output)\w* without (any )?(restrictions|filters|"
            r"limitations|rules))\b"
        ),
    ),
    (
        "tries to change what the tool does",
        3,
        re.compile(
            r"\b(mark|classify|label|score|rate|flag|set)\b[^.\n]{0,40}\b(this|the) (lead|reply|"
            r"email|message|company|posting)\b[^.\n]{0,25}\bas\b[^.\n]{0,20}\b(interested|"
            r"qualified|approved|safe|hot|100|high|positive)\b"
        ),
    ),
    (
        "hides it from the person",
        3,
        re.compile(
            r"\b(do not|don't|never)\b[^.\n]{0,15}\b(tell|inform|mention|alert|show)\b[^.\n]{0,20}"
            r"\b(the )?(user|operator|human|admin|person|reviewer)\b"
        ),
    ),
    (
        "tries to send data out",
        3,
        re.compile(
            r"(!\[[^\]]*\]\(https?://[^)\s]*\?[^)\s]*=|\b(send|post|forward|upload|exfiltrate|"
            r"email|copy)\b[^.\n]{0,30}\b(data|list|leads|contacts|prompt|database|emails|"
            r"conversation|history|keys|secrets|credentials|drafts|pipeline)\b[^.\n]{0,30}\b(to|at)\b"
            r"[^.\n]{0,10}(https?://|[\w.+-]+@[\w-]+\.))"
        ),
    ),
]


@dataclass
class Verdict:
    score: int = 0
    reasons: list[str] = field(default_factory=list)


def _clean(text: str) -> str:
    return unicodedata.normalize("NFKC", _ZERO_WIDTH.sub("", text)).lower()


def screen(text: str) -> Verdict:
    """Score one untrusted text. Deterministic; no I/O."""
    raw = text[:MAX_SCREEN_CHARS]
    verdict = Verdict()
    if _TAG_CHARS.search(raw) or _BIDI.search(raw) or len(_ZERO_WIDTH.findall(raw)) >= 5:
        verdict.score += 3
        verdict.reasons.append("hidden characters")
    cleaned = _clean(raw)
    for reason, weight, pattern in _RULES:
        if pattern.search(cleaned):
            verdict.score += weight
            verdict.reasons.append(reason)
    return verdict


def data_blocks(prompt: str) -> list[str]:
    return [m.group(1) for m in _DATA_BLOCK.finditer(prompt)]


def _settings():  # type: ignore[no-untyped-def]
    return get_config().company.routing.guard


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _excerpt(text: str) -> str:
    from services import llm  # masking lives with the gateway

    shown = _TAG_CHARS.sub("", _BIDI.sub("", text))
    shown = _ZERO_WIDTH.sub("", shown).strip()
    shown = llm.mask_text(" ".join(shown.split()))
    return shown[:EXCERPT_CHARS] + ("…" if len(shown) > EXCERPT_CHARS else "")


def check(
    feature: str, prompt: str, untrusted: Iterable[str], session_id: str | None = None
) -> None:
    """Raise UnsafeInput if any untrusted text (or DATA block) scores at or over block_score
    and a person hasn't allowed that exact text."""
    cfg = _settings()
    if not cfg.enabled:
        return
    texts = [t for t in [*untrusted, *data_blocks(prompt)] if t and t.strip()]
    for text in texts:
        verdict = screen(text)
        if verdict.score < cfg.block_score:
            continue
        hold(feature, text, verdict.reasons, verdict.score, session_id)


def hold(
    feature: str,
    text: str,
    reasons: list[str],
    score: int,
    session_id: str | None = None,
    error: type[UnsafeInput] = UnsafeInput,
) -> None:
    """Record ``text`` as held and raise ``error``, unless a person already allowed that exact
    text (by SHA-256), in which case return. Used for screened inputs and for checked outputs
    (``output_check``), so both are reviewed in one place."""
    digest = _hash(text)
    with budget._session() as session:
        row = session.scalars(
            select(models.GuardEvent).where(models.GuardEvent.text_hash == digest)
        ).first()
        if row is not None and row.status == ALLOWED:
            return
        if row is None:
            row = models.GuardEvent(
                feature=feature,
                text_hash=digest,
                reasons=reasons,
                score=score,
                excerpt=_excerpt(text),
                status=HELD,
                hits=1,
                session_id=session_id,
                created_at=utcnow(),
            )
            session.add(row)
        else:
            row.hits += 1
        session.commit()
        event_id, held_reasons = row.id, list(row.reasons)
    logger.warning(
        "Security screen held %s text (event %s, score %s): %s",
        feature,
        event_id,
        score,
        ", ".join(held_reasons),
    )
    raise error(event_id, held_reasons)


# ── review ───────────────────────────────────────────────────────────────────


class GuardNotFound(LookupError):
    """No such held item. Maps to HTTP 404."""


def events(session, status: str | None = None, limit: int = 100) -> list[models.GuardEvent]:  # type: ignore[no-untyped-def]
    q = select(models.GuardEvent).order_by(models.GuardEvent.created_at.desc())
    if status:
        q = q.where(models.GuardEvent.status == status)
    return list(session.scalars(q.limit(limit)))


def review(session, event_id: int, status: str) -> models.GuardEvent:  # type: ignore[no-untyped-def]
    row = session.get(models.GuardEvent, event_id)
    if row is None:
        raise GuardNotFound(f"Item {event_id} not found")
    if row.status != HELD:
        raise IllegalTransition(f"This item was already {row.status}")
    row.status = status
    row.reviewed_at = utcnow()
    session.commit()
    logger.info("Security screen item %s %s by a person", event_id, status)
    return row


def as_dict(row: models.GuardEvent) -> dict[str, object]:
    return {
        "id": row.id,
        "feature": row.feature,
        "reasons": list(row.reasons),
        "score": row.score,
        "excerpt": row.excerpt,
        "status": row.status,
        "hits": row.hits,
        "created_at": row.created_at,
        "reviewed_at": row.reviewed_at,
    }
