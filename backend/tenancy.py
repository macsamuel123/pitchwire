"""Workspaces (M39): every lead, email, post and log row belongs to one workspace.

The current workspace is a context variable, set per request by ``WorkspaceMiddleware`` from
the ``X-Workspace-Id`` header the dashboard's server-side proxy sends (the backend trusts it
because only the proxy holds ``API_TOKEN``). It defaults to workspace 1, so a self-hosted
deployment with one workspace needs nothing.

Every ORM query on a ``Tenant`` model is filtered to the current workspace automatically
(``do_orm_execute`` adds the criteria), and new rows take the current workspace by default.
Code that must see every workspace (the scheduler choosing whom to run) opts out with
``execution_options(all_workspaces=True)``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from sqlalchemy import ForeignKey, Integer, event
from sqlalchemy.orm import (
    Mapped,
    ORMExecuteState,
    Session,
    declared_attr,
    mapped_column,
    with_loader_criteria,
)

DEFAULT_WORKSPACE = 1
HEADER = "x-workspace-id"

_current: ContextVar[int] = ContextVar("workspace_id", default=DEFAULT_WORKSPACE)


def current() -> int:
    return _current.get()


@contextmanager
def use(workspace_id: int) -> Iterator[None]:
    """Run a block as ``workspace_id`` (scheduled jobs, CLI, tests)."""
    token = _current.set(workspace_id)
    try:
        yield
    finally:
        _current.reset(token)


class Tenant:
    """Mixin for every table whose rows belong to a workspace."""

    @declared_attr
    def workspace_id(cls) -> Mapped[int]:  # noqa: N805
        return mapped_column(
            Integer,
            ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
            default=current,
        )


@event.listens_for(Session, "do_orm_execute")
def _scope_to_workspace(state: ORMExecuteState) -> None:
    if state.execution_options.get("all_workspaces"):
        return
    if not (state.is_select or state.is_update or state.is_delete):
        return
    workspace_id = current()
    state.statement = state.statement.options(
        with_loader_criteria(
            Tenant,
            lambda cls: cls.workspace_id == workspace_id,
            include_aliases=True,
        )
    )


class WorkspaceMiddleware:
    """Pure ASGI middleware: sets the current workspace for the whole request, including the
    background tasks that run after the response. A malformed header is 404 here; whether the
    workspace exists is checked after the token, in ``auth.require_token``."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        raw = ""
        for name, value in scope.get("headers", []):
            if name.decode("latin-1").lower() == HEADER:
                raw = value.decode("latin-1").strip()
                break
        if not raw:
            await self.app(scope, receive, send)
            return
        if not raw.isdigit() or int(raw) < 1:
            await _not_found(send)
            return
        token = _current.set(int(raw))
        try:
            await self.app(scope, receive, send)
        finally:
            _current.reset(token)


def workspace_exists(workspace_id: int) -> bool:
    import db as app_db
    import models

    with app_db.SessionLocal() as session:
        return session.get(models.Workspace, workspace_id) is not None


async def _not_found(send: Any) -> None:
    body = b'{"detail":"No such workspace"}'
    await send(
        {
            "type": "http.response.start",
            "status": 404,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
