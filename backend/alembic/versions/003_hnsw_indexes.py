"""HNSW vector indexes for cosine similarity search

Revision ID: 003
Revises: 002
Create Date: 2026-04-21
"""

from alembic import op

revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # HNSW indexes are a pgvector feature; other databases have no vector index.
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("""
        CREATE INDEX ix_leads_jd_embedding_hnsw
        ON leads USING hnsw (jd_embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)
    op.execute("""
        CREATE INDEX ix_capabilities_embedding_hnsw
        ON capabilities USING hnsw (vector_embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("DROP INDEX IF EXISTS ix_leads_jd_embedding_hnsw")
    op.execute("DROP INDEX IF EXISTS ix_capabilities_embedding_hnsw")
