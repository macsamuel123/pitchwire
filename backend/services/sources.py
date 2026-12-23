"""The job-board sources Pitchwire supports and whether each has its keys (M6, used by M12)."""

from __future__ import annotations

from dataclasses import dataclass

from services import credentials


@dataclass(frozen=True)
class Source:
    key: str
    label: str
    env_keys: tuple[str, ...]

    def configured(self) -> bool:
        return all(credentials.get(name) for name in self.env_keys)


SOURCES: tuple[Source, ...] = (
    Source("adzuna", "Adzuna", ("ADZUNA_APP_ID", "ADZUNA_APP_KEY")),
    Source("theirstack", "TheirStack", ("THEIRSTACK_KEY",)),
    Source("serpapi", "SerpApi (Google Jobs)", ("SERPAPI_KEY",)),
    Source("jsearch", "JSearch", ("RAPIDAPI_KEY",)),
)
