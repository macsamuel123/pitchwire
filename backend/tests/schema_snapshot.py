"""Reflect a migrated database into plain JSON, so schemas can be compared across commits."""

from __future__ import annotations

from typing import Any

from sqlalchemy import MetaData, create_engine


def reflect(url: str) -> dict[str, Any]:
    engine = create_engine(url)
    try:
        meta = MetaData()
        meta.reflect(bind=engine)
        tables: dict[str, Any] = {}
        for name in sorted(meta.tables):
            table = meta.tables[name]
            tables[name] = {
                "columns": [
                    {
                        "name": c.name,
                        "type": str(c.type),
                        "nullable": bool(c.nullable),
                        "primary_key": bool(c.primary_key),
                    }
                    for c in table.columns
                ],
                "indexes": sorted(
                    [
                        {
                            "name": i.name,
                            "columns": [c.name for c in i.columns],
                            "unique": bool(i.unique),
                        }
                        for i in table.indexes
                    ],
                    key=lambda i: str(i["name"]),
                ),
                "foreign_keys": sorted(
                    f"{fk.parent.name}->{fk.target_fullname}" for fk in table.foreign_keys
                ),
            }
        return tables
    finally:
        engine.dispose()
