"""M1-C3: the shared fixtures and the network block."""

import socket

import pytest
from pytest_socket import SocketBlockedError
from sqlalchemy import inspect


def test_unmarked_test_cannot_open_a_socket_M1_C3() -> None:
    with pytest.raises(SocketBlockedError):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect(("127.0.0.1", 9))


def test_db_fixture_is_migrated_to_head_M1_C3(db) -> None:  # type: ignore[no-untyped-def]
    tables = set(inspect(db.get_bind()).get_table_names())
    assert {"leads", "capabilities", "alembic_version"} <= tables


def test_client_fixture_serves_requests_M1_C3(client) -> None:  # type: ignore[no-untyped-def]
    assert client.get("/health").status_code == 200
