"""Saved settings and keys per workspace (M40)

- workspace_settings and credentials gain workspace_id as part of the primary key (foreign key
  to workspaces, cascade). Existing rows belong to workspace 1. Each table is rebuilt (create,
  copy, drop, rename) because its primary key changes.

Data policy: upgrade keeps every row in workspace 1. Downgrade keeps only workspace 1's rows
(the old primary keys can't hold more than one workspace).
"""

import sqlalchemy as sa

from alembic import op

revision = "024"
down_revision = "023"
branch_labels = None
depends_on = None


def _settings_columns(with_workspace: bool) -> list[sa.Column]:  # type: ignore[type-arg]
    columns: list[sa.Column] = []  # type: ignore[type-arg]
    if with_workspace:
        columns.append(
            sa.Column(
                "workspace_id",
                sa.Integer(),
                sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
                primary_key=True,
            )
        )
    return columns


TABLES = {
    "workspace_settings": ("section", sa.String(32), "value"),
    "credentials": ("name", sa.String(64), "value_encrypted"),
}


def _rebuild(table: str, with_workspace: bool) -> None:
    key, key_type, value = TABLES[table]
    temp = f"{table}_new"
    op.create_table(
        temp,
        *_settings_columns(with_workspace),
        sa.Column(key, key_type, primary_key=True),
        sa.Column(value, sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    if with_workspace:
        op.execute(
            sa.text(
                f"INSERT INTO {temp} (workspace_id, {key}, {value}, updated_at) "
                f"SELECT 1, {key}, {value}, updated_at FROM {table}"
            )
        )
    else:
        op.execute(
            sa.text(
                f"INSERT INTO {temp} ({key}, {value}, updated_at) "
                f"SELECT {key}, {value}, updated_at FROM {table} WHERE workspace_id = 1"
            )
        )
    op.drop_table(table)
    op.rename_table(temp, table)


def upgrade() -> None:
    for table in TABLES:
        _rebuild(table, with_workspace=True)


def downgrade() -> None:
    for table in TABLES:
        _rebuild(table, with_workspace=False)
