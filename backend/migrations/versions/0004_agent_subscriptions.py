"""Add tenant-scoped agent_subscriptions table for SSE and HMAC webhook push events.

Revision ID: 0004_agent_subscriptions
Revises: 0003_context_embeddings
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from app.models.base import JSONType

revision: str = "0004_agent_subscriptions"
down_revision: str | None = "0003_context_embeddings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_subscriptions",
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
            "agent_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("agents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("callback_url", sa.String(length=1024), nullable=False),
        sa.Column("secret", sa.String(length=255), nullable=False),
        sa.Column("event_types", JSONType, nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_agent_subscriptions_org_repo",
        "agent_subscriptions",
        ["organization_id", "repository_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_agent_subscriptions_org_repo", table_name="agent_subscriptions")
    op.drop_table("agent_subscriptions")
