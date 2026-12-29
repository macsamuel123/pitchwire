"""The only gateway to LLMs and embeddings.

This is the only module that imports ``anthropic`` or ``openai`` and the only one that builds a
Langfuse client. Every call:

1. must run inside ``budget.run_scope`` (a user action or scheduled job);
2. is checked against the spend caps using its worst-case cost
   (``ceil(prompt_chars / 4)`` input tokens plus ``max_tokens`` output tokens);
3. is recorded as an ``llm_usage`` row with its real token counts and integer micro-dollar cost;
4. is traced to Langfuse with ``project``, ``feature`` and ``environment`` tags and the run's
   ``session_id``. Emails and phone numbers are masked and long strings truncated first.
   Tracing never raises; without keys it is a silent no-op;
5. (M55) gets its model tier from ``model_router.choose``, recorded with the reason;
6. (M55) has its untrusted text screened by ``guard.check`` first: the strings the call site
   passes as ``untrusted`` and every ``<<<DATA`` block in the prompt. Held text never reaches
   a model.

With FAKE_PROVIDERS=true, calls go to ``backend/fakes/llm.py`` and nothing leaves the process.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Callable, Sequence
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Literal

import runtime
from fakes.llm import fake_embeddings, fake_llm
from services import budget, credentials, guard, model_router, pricing, providers
from services.errors import ProviderError, ProviderUnavailable

logger = logging.getLogger(__name__)

ModelTier = Literal["default", "fast"]
COMPLETION_PROVIDER = "anthropic"
EMBEDDING_PROVIDER = "openai"
TRACING_PROVIDER = "langfuse"

EMBEDDING_DIMS = 1536
MAX_TRACE_CHARS = 4000
TRUNCATION_MARK = "…[truncated]"

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Seven or more digits with optional separators, optionally prefixed with +.
_PHONE = re.compile(r"(?<![\w])\+?\d[\d\s().-]{5,}\d(?![\w])")


# ── masking ───────────────────────────────────────────────────────────────────


def mask_text(text: str) -> str:
    masked = _PHONE.sub("[phone]", _EMAIL.sub("[email]", text))
    if len(masked) > MAX_TRACE_CHARS:
        masked = masked[:MAX_TRACE_CHARS] + TRUNCATION_MARK
    return masked


def mask(data: Any) -> Any:
    """Mask emails and phone numbers and truncate long strings anywhere inside ``data``."""
    if isinstance(data, str):
        return mask_text(data)
    if isinstance(data, dict):
        return {key: mask(value) for key, value in data.items()}
    if isinstance(data, (list, tuple)):
        return [mask(value) for value in data]
    return data


def _langfuse_mask(*, data: Any, **_: Any) -> Any:
    return mask(data)


# ── models ────────────────────────────────────────────────────────────────────


def model_for(tier: ModelTier) -> str:
    if tier == "fast":
        return os.environ.get("LLM_MODEL_FAST", "").strip() or pricing.FAST_MODEL
    return os.environ.get("LLM_MODEL_DEFAULT", "").strip() or pricing.DEFAULT_MODEL


# ── Langfuse ──────────────────────────────────────────────────────────────────

_UNSET = object()
_langfuse: Any = _UNSET


def _build_langfuse(**options: Any) -> Any:
    from langfuse import Langfuse

    return Langfuse(**options)


# Tests replace this to count constructions without the real SDK.
langfuse_factory: Callable[..., Any] = _build_langfuse


def set_langfuse_client(client: Any) -> None:
    """Replace the tracing client (tests pass a fake; ``None`` disables tracing)."""
    global _langfuse
    _langfuse = client


def reset_langfuse_client() -> None:
    global _langfuse
    _langfuse = _UNSET
    _langfuse_by_key.clear()


# Real tracing clients, one per Langfuse key (M40): each workspace traces to its own project.
_langfuse_by_key: dict[tuple[str, str, str], Any] = {}


def _get_langfuse() -> Any:
    if _langfuse is not _UNSET:  # set by tests
        return _langfuse
    try:
        providers.ensure_allowed(TRACING_PROVIDER, "observability", quiet=True)
    except providers.ProviderNotAllowed:
        return None  # reported once at startup by tracing_status()
    public_key = credentials.get("LANGFUSE_PUBLIC_KEY")
    secret_key = credentials.get("LANGFUSE_SECRET_KEY")
    if not public_key or not secret_key:
        return None
    host = credentials.get("LANGFUSE_HOST") or "https://cloud.langfuse.com"
    key = (public_key, secret_key, host)
    if key not in _langfuse_by_key:
        try:
            _langfuse_by_key[key] = langfuse_factory(
                public_key=public_key,
                secret_key=secret_key,
                host=host,
                environment=runtime.environment(),
                mask=_langfuse_mask,
            )
        except Exception:
            logger.warning("Langfuse client could not be created; tracing is off", exc_info=True)
            _langfuse_by_key[key] = None
    return _langfuse_by_key[key]


def tracing_status() -> None:
    """Called once at startup: warn when compliance.yaml doesn't allow the tracing provider."""
    if not providers.is_allowed(TRACING_PROVIDER, "observability"):
        logger.warning(
            "Tracing is off: %r is not in the compliance config's "
            "allowed_providers.observability. Usage rows and spend caps still apply.",
            TRACING_PROVIDER,
        )


def _safe(action: Callable[[], Any]) -> Any:
    try:
        return action()
    except Exception:
        logger.warning("Langfuse call failed; continuing without it", exc_info=True)
        return None


_FAILED = object()


def _safe_or_failed(action: Callable[[], Any]) -> Any:
    try:
        return action()
    except Exception:
        logger.warning("Langfuse call failed; continuing without it", exc_info=True)
        return _FAILED


def _trace(
    run: budget.RunState,
    *,
    feature: str,
    model: str,
    input_data: Any,
    output: Any,
    input_tokens: int,
    output_tokens: int,
    cost_micros: int,
) -> tuple[str | None, str | None]:
    """Trace one call. Returns its (trace id, observation id), or Nones when tracing is off."""
    client = _get_langfuse()
    if client is None:
        return None, None
    generation = _safe(
        lambda: client.start_generation(
            name=feature, model=model, input=mask(input_data), metadata={"feature": feature}
        )
    )
    if generation is None:
        return None, None
    _safe(
        lambda: generation.update_trace(
            name=run.name,
            session_id=run.session_id,
            tags=[
                "project=pitchwire",
                f"feature={feature}",
                f"environment={runtime.environment()}",
            ],
        )
    )
    _safe(
        lambda: generation.update(
            output=mask(output),
            usage_details={"input": input_tokens, "output": output_tokens},
            cost_details={"total": cost_micros / 1_000_000},
        )
    )
    _safe(generation.end)
    return getattr(generation, "trace_id", None), getattr(generation, "id", None)


@dataclass(frozen=True)
class CallRecord:
    """What the last completion in this context cost and where it was traced (M18)."""

    feature: str
    model: str
    cost_micros: int
    trace_id: str | None
    observation_id: str | None


_last_call: ContextVar[CallRecord | None] = ContextVar("pitchwire_last_call", default=None)


def last_call() -> CallRecord | None:
    return _last_call.get()


def post_score(call: CallRecord, name: str, value: float, comment: str | None = None) -> bool:
    """Attach a numeric score to ``call``'s trace in Langfuse (M18). Returns False, and does
    nothing, when tracing is off or the call wasn't traced; a Langfuse error is logged, never
    raised. The comment is masked like every other traced string."""
    client = _get_langfuse()
    if client is None or call.trace_id is None:
        return False
    result = _safe_or_failed(
        lambda: client.create_score(
            name=name,
            value=float(value),
            trace_id=call.trace_id,
            observation_id=call.observation_id,
            data_type="NUMERIC",
            comment=mask(comment) if comment else None,
        )
    )
    return result is not _FAILED


def flush() -> None:
    """Send buffered traces. Call at shutdown and at the end of every CLI."""
    clients = [_langfuse] if _langfuse is not _UNSET else list(_langfuse_by_key.values())
    for client in clients:
        if client is not None:
            _safe(client.flush)


# ── real providers ────────────────────────────────────────────────────────────

# One client per key (M40): workspaces bring their own keys.
_anthropic_clients: dict[str, Any] = {}
_openai_clients: dict[str, Any] = {}


def reset_clients() -> None:
    """Rebuild provider clients on next use, after a key is saved in Settings (M38)."""
    _anthropic_clients.clear()
    _openai_clients.clear()


def check_key(provider: str) -> tuple[bool, str]:
    """Settings → Connections → Test (M38): a free call that proves the key works
    (listing models costs nothing). Fakes always pass."""
    kind_provider = COMPLETION_PROVIDER if provider == "anthropic" else EMBEDDING_PROVIDER
    providers.ensure_allowed(kind_provider, "llm")
    if runtime.fake_providers():
        return True, "Connected (fake providers)."
    name = "ANTHROPIC_API_KEY" if provider == "anthropic" else "OPENAI_API_KEY"
    if not credentials.get(name):
        return False, "No key saved yet."
    try:
        client = _anthropic() if provider == "anthropic" else _openai()
        client.models.list()
    except Exception as exc:  # the SDKs raise many types; the class name says which (M57)
        logger.info("Key check for %s failed: %s", provider, type(exc).__name__)
        return False, key_check_message(type(exc).__name__)
    return True, "Connected."


_REFUSED = ("AuthenticationError", "PermissionDeniedError")
_UNREACHABLE = ("APIConnectionError", "APITimeoutError", "ConnectError", "ConnectTimeout")


def _call_failed(provider: str, error: str) -> ProviderError:
    """The error for a failed call, from the SDK error's class name only (no provider text).
    A refused key or no connection is ProviderUnavailable: the next call would fail too."""
    if error in _REFUSED:
        return ProviderUnavailable(
            f"{provider} refused the key. Check it in Settings → Connections."
        )
    if error in _UNREACHABLE:
        return ProviderUnavailable(f"Couldn't reach {provider} from the server.")
    return ProviderError(f"{provider} call failed ({error}).")


def key_check_message(error: str) -> str:
    """What a failed key check means, from the SDK error's class name. The error text itself
    is never shown, so nothing from the provider's response reaches the browser."""
    if error in _REFUSED:
        return "The key was refused. Check it was copied whole, or make a new one."
    if error in _UNREACHABLE:
        return "Couldn't reach the provider from the server. Try again in a minute."
    if error == "RateLimitError":
        return "The provider is rate-limiting this key. Wait a minute and test again."
    if error == "BadRequestError":
        return "The provider turned the request down; check the account has credit."
    return f"The check failed ({error}). Try again, or make a new key."


def _anthropic() -> Any:
    key = credentials.get("ANTHROPIC_API_KEY")
    if key not in _anthropic_clients:
        import anthropic

        _anthropic_clients[key] = anthropic.Anthropic(api_key=key)
    return _anthropic_clients[key]


def _openai() -> Any:
    key = credentials.get("OPENAI_API_KEY")
    if key not in _openai_clients:
        import openai

        _openai_clients[key] = openai.OpenAI(api_key=key)
    return _openai_clients[key]


def _anthropic_complete(
    *, model: str, system: str | None, prompt: str, max_tokens: int
) -> tuple[str, int, int]:
    kwargs: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        kwargs["system"] = system
    if not credentials.get("ANTHROPIC_API_KEY"):
        raise ProviderUnavailable(
            "No Anthropic key is set. Add it in Settings → Connections, or set ANTHROPIC_API_KEY."
        )
    try:
        message = _anthropic().messages.create(**kwargs)
    except Exception as exc:
        raise _call_failed("Anthropic", type(exc).__name__) from exc
    text = "".join(getattr(block, "text", "") for block in message.content)
    return text, int(message.usage.input_tokens), int(message.usage.output_tokens)


def _openai_embed(*, model: str, texts: list[str]) -> tuple[list[list[float]], int]:
    if not credentials.get("OPENAI_API_KEY"):
        raise ProviderUnavailable(
            "No OpenAI key is set. Add it in Settings → Connections, or set OPENAI_API_KEY."
        )
    try:
        response = _openai().embeddings.create(input=texts, model=model, dimensions=EMBEDDING_DIMS)
    except Exception as exc:
        raise _call_failed("OpenAI", type(exc).__name__) from exc
    vectors = [list(item.embedding) for item in response.data]
    return vectors, int(response.usage.prompt_tokens)


# ── public API ────────────────────────────────────────────────────────────────


def complete(
    feature: str,
    prompt: str,
    *,
    max_tokens: int,
    tier: ModelTier = "default",
    system: str | None = None,
    untrusted: Sequence[str] = (),
    model: str | None = None,
) -> str:
    """One routed, screened, capped, recorded and traced completion. Returns the text.

    ``untrusted`` is text from outside (a posting, a reply, a web page) that the prompt
    contains; it is screened along with every ``<<<DATA`` block before anything is sent.
    ``model`` skips routing and uses that model (the eval harness compares models, M18); an
    unknown model is priced at the most expensive entry, so the caps still hold."""
    providers.ensure_allowed(COMPLETION_PROVIDER, "llm")
    prompt_chars = len(prompt) + len(system or "")
    route = model_router.choose(feature, tier, prompt_chars)
    if model:
        route = model_router.Route(route.tier, model_router.CALLER)
    else:
        model = model_for(route.tier)
    run = budget.check_llm_budget(pricing.estimate_complete_micros(model, prompt_chars, max_tokens))
    guard.check(feature, prompt, untrusted, session_id=run.session_id)
    if runtime.fake_providers():
        text, input_tokens, output_tokens = fake_llm.complete(
            model=model, system=system, prompt=prompt, max_tokens=max_tokens, feature=feature
        )
    else:
        text, input_tokens, output_tokens = _anthropic_complete(
            model=model, system=system, prompt=prompt, max_tokens=max_tokens
        )
    cost = pricing.actual_cost_micros(model, input_tokens, output_tokens)
    budget.record_llm_usage(
        run,
        feature=feature,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost=cost,
        tier=route.tier,
        route_reason=route.reason,
    )
    trace_id, observation_id = _trace(
        run,
        feature=feature,
        model=model,
        input_data={"system": system, "prompt": prompt},
        output=text,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_micros=cost,
    )
    _last_call.set(CallRecord(feature, model, cost, trace_id, observation_id))
    return text.strip()


def embed_batch(feature: str, texts: list[str]) -> list[list[float]]:
    """Embed several texts in one capped, recorded and traced call."""
    providers.ensure_allowed(EMBEDDING_PROVIDER, "llm")
    clean = [text.replace("\n", " ").strip() or " " for text in texts]
    model = pricing.EMBEDDING_MODEL
    run = budget.check_llm_budget(pricing.estimate_embed_micros(model, sum(map(len, clean))))
    if runtime.fake_providers():
        vectors, input_tokens = fake_embeddings.embed(model=model, texts=clean)
    else:
        vectors, input_tokens = _openai_embed(model=model, texts=clean)
    cost = pricing.actual_cost_micros(model, input_tokens, 0)
    budget.record_llm_usage(
        run, feature=feature, model=model, input_tokens=input_tokens, output_tokens=0, cost=cost
    )
    _trace(
        run,
        feature=feature,
        model=model,
        input_data=clean,
        output=f"{len(vectors)} embeddings",
        input_tokens=input_tokens,
        output_tokens=0,
        cost_micros=cost,
    )
    return vectors


def embed(feature: str, text: str) -> list[float]:
    providers.ensure_allowed(EMBEDDING_PROVIDER, "llm")
    return embed_batch(feature, [text])[0]


def embeddings_allowed() -> bool:
    return providers.is_allowed(EMBEDDING_PROVIDER, "llm")
