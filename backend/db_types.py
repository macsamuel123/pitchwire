"""Portable column types.

``Embedding`` is a pgvector ``vector(n)`` column on PostgreSQL and a JSON list everywhere
else, so the same models and migrations run on PostgreSQL in production and on SQLite in
unit tests. The pgvector distance operators stay available on the column; they only work
on PostgreSQL.
"""

from __future__ import annotations

from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Float
from sqlalchemy.engine import Dialect
from sqlalchemy.sql.operators import OperatorType
from sqlalchemy.types import TypeDecorator, TypeEngine


class Embedding(TypeDecorator[Any]):
    """A fixed-size float vector: pgvector on PostgreSQL, JSON elsewhere."""

    impl = JSON
    cache_ok = True

    def __init__(self, dim: int) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[Any]:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Vector(self.dim))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value: Any, dialect: Dialect) -> Any:
        if value is None or dialect.name == "postgresql":
            return value
        return [float(x) for x in value]

    def process_result_value(self, value: Any, dialect: Dialect) -> Any:
        if value is None or dialect.name == "postgresql":
            return value
        return [float(x) for x in value]

    class comparator_factory(TypeDecorator.Comparator[Any]):  # noqa: N801 (SQLAlchemy hook name)
        """pgvector distance operators (PostgreSQL only)."""

        def _distance(self, op: str, other: Any) -> Any:
            operator: OperatorType = self.op(op, return_type=Float)  # type: ignore[assignment]
            return operator(other)

        def l2_distance(self, other: Any) -> Any:
            return self._distance("<->", other)

        def max_inner_product(self, other: Any) -> Any:
            return self._distance("<#>", other)

        def cosine_distance(self, other: Any) -> Any:
            return self._distance("<=>", other)
