"""M4-C1 and M4-C2: the bearer-token guard and its startup check."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from conftest import TEST_API_TOKEN
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

import auth

BACKEND = Path(__file__).resolve().parents[1]
EXEMPT = {("GET", "/health"), ("GET", "/unsubscribe"), ("POST", "/hooks/engagers/{secret}")}


def _concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1", path)


def _routes() -> list[tuple[str, str]]:
    from main import app

    found = []
    for route in app.routes:
        if isinstance(route, APIRoute):
            for method in sorted(route.methods - {"HEAD"}):
                found.append((method, route.path))
    return found


def test_every_route_needs_the_token_M4_C1(client: TestClient) -> None:
    routes = _routes()
    assert len(routes) > 20
    anonymous = TestClient(client.app, raise_server_exceptions=False)
    wrong = {"Authorization": "Bearer " + "x" * len(TEST_API_TOKEN)}
    for method, path in routes:
        url = _concrete(path)
        if (method, path) in EXEMPT:
            assert anonymous.request(method, url).status_code != 401, (method, path)
            continue
        assert anonymous.request(method, url).status_code == 401, (method, path)
        assert anonymous.request(method, url, headers=wrong).status_code == 401, (method, path)
        assert (
            anonymous.request(method, url, headers={"Authorization": TEST_API_TOKEN}).status_code
            == 401
        )


def test_every_route_passes_auth_with_the_token_M4_C1(client: TestClient) -> None:
    authed = TestClient(
        client.app,
        raise_server_exceptions=False,
        headers={"Authorization": f"Bearer {TEST_API_TOKEN}"},
    )
    for method, path in _routes():
        response = authed.request(method, _concrete(path), json={})
        assert response.status_code != 401, (method, path, response.text[:200])


def test_health_is_open_and_static_files_are_guarded_M4_C1(client: TestClient) -> None:
    anonymous = TestClient(client.app)
    assert anonymous.get("/health").status_code == 200
    assert anonymous.get("/static/decks/lead_1.html").status_code == 401
    assert client.get("/static/../main.py").status_code == 404


def test_token_compare_uses_hmac_compare_digest_M4_C1() -> None:
    tree = ast.parse((BACKEND / "auth.py").read_text())
    calls = {
        f"{node.func.value.id}.{node.func.attr}"
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
    }
    assert "hmac.compare_digest" in calls
    # No plain == / != on the token anywhere in the guard.
    compares = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Compare)
        and any(
            isinstance(side, ast.Name) and side.id in {"given", "expected"}
            for side in [node.left, *node.comparators]
        )
    ]
    assert compares == []


@pytest.mark.parametrize(
    ("environment", "fakes", "token", "ok"),
    [
        ("prod", "false", "", False),  # unset
        ("prod", "false", "short-token", False),  # too short
        ("prod", "false", "p" * 32, True),  # long enough
        ("test", "true", "", False),  # fakes alone are not enough
        ("dev", "true", "", True),  # local dev on fakes may skip it
    ],
)
def test_startup_token_rules_M4_C2(
    monkeypatch: pytest.MonkeyPatch, environment: str, fakes: str, token: str, ok: bool
) -> None:
    monkeypatch.setenv("ENVIRONMENT", environment)
    monkeypatch.setenv("FAKE_PROVIDERS", fakes)
    monkeypatch.setenv("API_TOKEN", token)
    if ok:
        auth.check_token_config()
    else:
        with pytest.raises(auth.TokenNotConfigured):
            auth.check_token_config()


def test_app_refuses_to_start_without_a_token_M4_C2(monkeypatch: pytest.MonkeyPatch) -> None:
    from main import app

    monkeypatch.setenv("FAKE_PROVIDERS", "false")
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.delenv("API_TOKEN")
    with pytest.raises(auth.TokenNotConfigured):
        with TestClient(app):
            pass
