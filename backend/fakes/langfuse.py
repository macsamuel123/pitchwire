"""A fake Langfuse client that records every call instead of sending it."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FakeGeneration:
    client: FakeLangfuse
    start: dict[str, Any]
    updates: list[dict[str, Any]] = field(default_factory=list)
    trace_updates: list[dict[str, Any]] = field(default_factory=list)
    ended: bool = False

    def update(self, **kwargs: Any) -> FakeGeneration:
        self.updates.append(kwargs)
        return self

    def update_trace(self, **kwargs: Any) -> FakeGeneration:
        self.trace_updates.append(kwargs)
        return self

    def end(self, **kwargs: Any) -> FakeGeneration:
        self.ended = True
        return self


@dataclass
class FakeLangfuse:
    generations: list[FakeGeneration] = field(default_factory=list)
    flushes: int = 0

    def start_generation(self, **kwargs: Any) -> FakeGeneration:
        generation = FakeGeneration(client=self, start=kwargs)
        self.generations.append(generation)
        return generation

    def flush(self) -> None:
        self.flushes += 1


class RaisingLangfuse:
    """Every method raises, to prove tracing failures never break a call."""

    def __getattr__(self, name: str) -> Any:
        def _raise(*args: Any, **kwargs: Any) -> Any:
            raise RuntimeError(f"langfuse {name} failed")

        return _raise
