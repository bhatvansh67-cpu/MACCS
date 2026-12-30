"""Add tenant-scoped context_embeddings table for hybrid vector retrieval.

Revision ID: 0003_context_embeddings
Revises: 0002_impact_acknowledgements
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from app.models.base import JSONType

revision: str = "0003_context_embeddings"
down_revision: str | None = "0002_impact_acknowledgements"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "context_embeddings",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "context_record_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("context_records.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("vector_json", JSONType, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("context_record_id", "model", name="uq_context_embedding_record_model"),
    )
    op.create_index(
        "ix_context_embeddings_org_repo",
        "context_embeddings",
        ["organization_id", "repository_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_context_embeddings_org_repo", table_name="context_embeddings")
    op.drop_table("context_embeddings")
