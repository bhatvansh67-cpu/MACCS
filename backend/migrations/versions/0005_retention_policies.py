"""Add org-scoped retention_policies.

Revision ID: 0005_retention_policies
Revises: 0004_agent_subscriptions
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_retention_policies"
down_revision: str | None = "0004_agent_subscriptions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "retention_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("context_retention_days", sa.Integer(), nullable=True),
        sa.Column("audit_retention_days", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("retention_policies")
