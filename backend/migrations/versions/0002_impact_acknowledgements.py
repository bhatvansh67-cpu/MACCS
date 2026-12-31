"""Add per-actor and per-task impact_acknowledgements table.

Revision ID: 0002_impact_acknowledgements
Revises: 0001_initial_schema
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_impact_acknowledgements"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "impact_acknowledgements",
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
            "impact_result_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("impact_results.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "actor_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "actor_agent_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("agents.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("task_id", sa.String(length=128), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_impact_acks_org_repo_impact",
        "impact_acknowledgements",
        ["organization_id", "repository_id", "impact_result_id"],
    )
    op.create_index(
        "ix_impact_acks_agent_task",
        "impact_acknowledgements",
        ["impact_result_id", "actor_agent_id", "task_id"],
    )
    op.create_index(
        "ix_impact_acks_user_task",
        "impact_acknowledgements",
        ["impact_result_id", "actor_user_id", "task_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_impact_acks_user_task", table_name="impact_acknowledgements")
    op.drop_index("ix_impact_acks_agent_task", table_name="impact_acknowledgements")
    op.drop_index("ix_impact_acks_org_repo_impact", table_name="impact_acknowledgements")
    op.drop_table("impact_acknowledgements")
