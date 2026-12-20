"""Write approved content to the site's own Postgres table (M25).

The site (a Lovable/Supabase app or anything else on Postgres) reads published posts from one
table, named in ``company.yaml`` ``content.publish.table`` and created with
``docs/publish_table.sql``. The connection string is the ``PUBLISH_DATABASE_URL`` secret.

Publishing is an upsert keyed on the slug, so publishing twice changes nothing; unpublishing
deletes the row. The destination must be on the ``publishing`` allow-list as ``postgres``.
Only post fields leave the process: title, slug, summary, body and timestamps.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime
from functools import lru_cache

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from services import providers
from services.errors import ProviderError

logger = logging.getLogger(__name__)

PROVIDER = "postgres"


class PublishNotConfigured(RuntimeError):
    """Publishing is off in config, or PUBLISH_DATABASE_URL isn't set. Maps to HTTP 409."""


def _failed(exc: Exception) -> str:
    return f"Couldn't write to the site's database ({type(exc).__name__})"


def database_url() -> str:
    return os.environ.get("PUBLISH_DATABASE_URL", "").strip()


@lru_cache(maxsize=4)
def _engine(url: str) -> Engine:
    if url.startswith("postgres://"):  # Supabase and Heroku-style URLs
        url = "postgresql://" + url[len("postgres://") :]
    if url.startswith("sqlite"):
        return sa.create_engine(url)
    return sa.create_engine(url, pool_pre_ping=True, pool_size=1, max_overflow=1)


def reset() -> None:
    """Forget cached engines (tests change PUBLISH_DATABASE_URL)."""
    _engine.cache_clear()


def table(name: str) -> sa.Table:
    return sa.Table(
        name,
        sa.MetaData(),
        sa.Column("slug", sa.Text, primary_key=True),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("summary", sa.Text, nullable=False),
        sa.Column("body_markdown", sa.Text, nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def _connect(table_name: str) -> tuple[Engine, sa.Table]:
    url = database_url()
    if not url:
        raise PublishNotConfigured("Set PUBLISH_DATABASE_URL to publish posts")
    providers.ensure_allowed(PROVIDER, "publishing")
    return _engine(url), table(table_name)


def upsert(
    table_name: str,
    *,
    slug: str,
    title: str,
    summary: str,
    body_markdown: str,
    published_at: datetime,
    updated_at: datetime,
    replaces_slug: str | None = None,
) -> None:
    """Make this version live; remove the old row when the slug changed."""
    engine, posts = _connect(table_name)
    row = {
        "slug": slug,
        "title": title,
        "summary": summary,
        "body_markdown": body_markdown,
        "published_at": published_at,
        "updated_at": updated_at,
    }
    changed = {k: v for k, v in row.items() if k not in ("slug", "published_at")}
    dialect = engine.dialect.name
    try:
        with engine.begin() as conn:
            if dialect == "postgresql":
                stmt = postgresql.insert(posts).values(**row)
                conn.execute(stmt.on_conflict_do_update(index_elements=["slug"], set_=changed))
            elif dialect == "sqlite":
                stmt_lite = sqlite.insert(posts).values(**row)
                conn.execute(stmt_lite.on_conflict_do_update(index_elements=["slug"], set_=changed))
            else:
                conn.execute(sa.delete(posts).where(posts.c.slug == slug))
                conn.execute(sa.insert(posts).values(**row))
            if replaces_slug and replaces_slug != slug:
                conn.execute(sa.delete(posts).where(posts.c.slug == replaces_slug))
    except SQLAlchemyError as exc:
        logger.error("Publishing to the site's database failed: %s", type(exc).__name__)
        raise ProviderError(
            f"Couldn't write to the site's database ({type(exc).__name__})"
        ) from exc


def remove(table_name: str, slug: str) -> None:
    engine, posts = _connect(table_name)
    try:
        with engine.begin() as conn:
            conn.execute(sa.delete(posts).where(posts.c.slug == slug))
    except SQLAlchemyError as exc:
        logger.error("Unpublishing from the site's database failed: %s", type(exc).__name__)
        raise ProviderError(
            f"Couldn't write to the site's database ({type(exc).__name__})"
        ) from exc
