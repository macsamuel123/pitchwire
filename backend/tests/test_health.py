"""M1-C4: the health check works with no environment beyond conftest.py."""


def test_health_returns_ok_M1_C4(client) -> None:  # type: ignore[no-untyped-def]
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
