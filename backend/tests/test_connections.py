"""Settings → Connections: API keys and the mailbox saved in the dashboard (M38)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import models
from services import credentials, email_sender, sources


def _by_key(data: list[dict]) -> dict[str, dict]:  # type: ignore[type-arg]
    return {c["key"]: c for c in data}


def test_m38_c1_list_shows_every_connection_without_values(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SERPAPI_KEY", "env-serpapi-key-123456")
    data = _by_key(client.get("/connections/").json())
    assert {"anthropic", "mailbox", "adzuna", "hunter", "langfuse"} <= set(data)
    serp = data["serpapi"]["fields"][0]
    assert serp["source"] == "server" and serp["preview"] == "••••3456"
    assert "env-serpapi-key-123456" not in client.get("/connections/").text
    assert data["anthropic"]["required"] and data["anthropic"]["testable"]


def test_m38_c2_a_saved_key_wins_over_the_env_and_is_encrypted_at_rest(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HUNTER_API_KEY", "from-env")
    response = client.put("/connections/hunter", json={"HUNTER_API_KEY": "saved-hunter-key-9876"})
    assert response.status_code == 200
    field = _by_key(response.json())["hunter"]["fields"][0]
    assert field["source"] == "saved" and field["preview"] == "••••9876"
    assert credentials.get("HUNTER_API_KEY") == "saved-hunter-key-9876"
    row = db.get(models.Credential, (1, "HUNTER_API_KEY"))
    assert row is not None and "saved-hunter-key" not in row.value_encrypted
    assert "saved-hunter-key-9876" not in response.text


def test_m38_c2_saving_empty_forgets_the_value_and_the_env_applies_again(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SERPAPI_KEY", "from-env")
    client.put("/connections/serpapi", json={"SERPAPI_KEY": "saved"})
    assert credentials.get("SERPAPI_KEY") == "saved"
    client.put("/connections/serpapi", json={"SERPAPI_KEY": ""})
    assert credentials.get("SERPAPI_KEY") == "from-env"
    client.put("/connections/serpapi", json={"SERPAPI_KEY": "again"})
    assert client.delete("/connections/serpapi").status_code == 200
    assert credentials.get("SERPAPI_KEY") == "from-env"


def test_m38_c2_saved_keys_survive_a_restart(client: TestClient, db: Session) -> None:
    client.put("/connections/adzuna", json={"ADZUNA_APP_ID": "app-1", "ADZUNA_APP_KEY": "key-1"})
    credentials.reset_memory()  # what a fresh process starts with
    # Read back from the database on first use (M40: per workspace, lazily).
    assert credentials.get("ADZUNA_APP_KEY") == "key-1"
    # The job sources see it straight away.
    assert next(s for s in sources.SOURCES if s.key == "adzuna").configured()


def test_m38_c3_the_mailbox_is_used_for_sending(client: TestClient) -> None:
    mailbox = {
        "SMTP_HOST": "smtp.mail.example",
        "SMTP_PORT": "465",
        "SMTP_USER": "maya@harborline.example",
        "SMTP_PASSWORD": "app-password-1234",
    }
    assert client.put("/connections/mailbox", json=mailbox).status_code == 200
    assert email_sender.smtp_settings() == (
        "smtp.mail.example",
        465,
        "maya@harborline.example",
        "app-password-1234",
    )
    view = _by_key(client.get("/connections/").json())["mailbox"]
    assert view["configured"] is True  # IMAP is optional
    assert (
        next(f for f in view["fields"] if f["name"] == "SMTP_HOST")["preview"]
        == mailbox["SMTP_HOST"]
    )


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"SMTP_PORT": "99999"}, "port"),
        ({"SMTP_PORT": "abc"}, "port"),
        ({"SMTP_HOST": "smtp.example.com/x"}, "server name"),
        ({"NOT_A_FIELD": "x"}, "unknown fields"),
    ],
)
def test_m38_c3_bad_values_are_refused(
    client: TestClient, values: dict[str, str], message: str
) -> None:
    response = client.put("/connections/mailbox", json=values)
    assert response.status_code == 422
    assert message in response.json()["detail"]


def test_m38_c3_private_servers_are_refused(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A saved mailbox or database must never point the server at its own network."""
    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.setattr(
        credentials,
        "resolve",
        lambda host: ["10.0.0.5"] if host == "internal.example" else ["93.184.216.34"],
    )
    for values in (
        {"SMTP_HOST": "127.0.0.1"},
        {"SMTP_HOST": "169.254.169.254"},
        {"IMAP_HOST": "internal.example"},
    ):
        response = client.put("/connections/mailbox", json=values)
        assert response.status_code == 422, values
        assert "isn't a public server" in response.json()["detail"]
    db_url = {"PUBLISH_DATABASE_URL": "postgres://u:p@internal.example/db"}
    assert client.put("/connections/publish", json=db_url).status_code == 422
    assert (
        client.put("/connections/mailbox", json={"SMTP_HOST": "smtp.public.example"}).status_code
        == 200
    )


def test_m38_c4_test_buttons_report_without_sending(client: TestClient) -> None:
    assert client.post("/connections/anthropic/test").json()["ok"] is True
    assert client.post("/connections/mailbox/test").json()["ok"] is True
    assert client.post("/connections/adzuna/test").status_code == 400
    assert client.post("/connections/nope/test").status_code == 404


def test_m38_c2_prod_needs_a_secrets_key_to_save(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("runtime.environment", lambda: "prod")
    monkeypatch.delenv("SECRETS_KEY", raising=False)
    response = client.put("/connections/hunter", json={"HUNTER_API_KEY": "k"})
    assert response.status_code == 422
    assert "SECRETS_KEY" in response.json()["detail"]
    monkeypatch.setenv("SECRETS_KEY", "not-a-fernet-key")
    assert (
        "isn't a valid key"
        in client.put("/connections/hunter", json={"HUNTER_API_KEY": "k"}).json()["detail"]
    )


@pytest.mark.parametrize(
    ("error", "starts"),
    [
        ("AuthenticationError", "The key was refused"),
        ("PermissionDeniedError", "The key was refused"),
        ("APIConnectionError", "Couldn't reach the provider"),
        ("RateLimitError", "The provider is rate-limiting"),
        ("BadRequestError", "The provider turned the request down"),
        ("SomethingNew", "The check failed (SomethingNew)"),
    ],
)
def test_m57_c4_a_failed_key_test_says_why(error: str, starts: str) -> None:
    from services import llm

    assert llm.key_check_message(error).startswith(starts)


def test_m57_c4_the_test_button_shows_the_reason_not_the_providers_text(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services import llm

    class AuthenticationError(Exception):
        pass

    class _Client:
        class models:  # noqa: N801
            @staticmethod
            def list() -> None:
                raise AuthenticationError("invalid x-api-key sk-ant-secret")

    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setattr(llm, "_anthropic", lambda: _Client())
    body = client.post("/connections/anthropic/test").json()
    assert body["ok"] is False and body["message"].startswith("The key was refused")
    assert "sk-ant" not in str(body)
