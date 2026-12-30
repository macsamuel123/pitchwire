"""M62: the seed's embedding gate reads the key through ``credentials.get``.

Case-study matching is only as good as its embeddings, and a deployment that saves its OpenAI
key in the dashboard (Settings → Connections) rather than as an ``OPENAI_API_KEY`` env var must
still get embeddings when it re-seeds. The gate used to look at the env var alone.
"""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from consultancy import seed
from services import credentials


def test_m62_c1_no_key_anywhere_disables_embeddings(
    config: None, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    assert seed.embeddings_enabled() is False


def test_m62_c2_key_saved_in_the_dashboard_enables_embeddings(
    config: None, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    # No env var — the key lives only in Settings → Connections, as on Fortune's deployment.
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    credentials.save(db, "openai", {"OPENAI_API_KEY": "sk-dashboard-saved-key"})
    assert seed.embeddings_enabled() is True


def test_m62_c3_env_var_still_enables_embeddings(
    config: None, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Self-hosters keep using the env var (workspace 1 falls back to it).
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env-key")
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    assert seed.embeddings_enabled() is True
