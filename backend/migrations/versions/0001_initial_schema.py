"""Initial MACCS / SCI baseline schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _json() -> sa.types.TypeEngine:
    return sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _ts_cols() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    # --- Identity & access ---
    op.create_table(
        "organizations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(100), nullable=False),
        *_ts_cols(),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("slug", name="uq_organizations_slug"),
    )
    op.create_index("ix_organizations_slug", "organizations", ["slug"], unique=True)

    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("github_user_id", sa.BigInteger(), nullable=True),
        sa.Column("username", sa.String(100), nullable=False),
        sa.Column("email", sa.String(320), nullable=True),
        sa.Column("display_name", sa.String(200), nullable=True),
        sa.Column("avatar_url", sa.String(500), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_ts_cols(),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("github_user_id", name="uq_users_github_user_id"),
        sa.UniqueConstraint("username", name="uq_users_username"),
    )
    op.create_index("ix_users_github_user_id", "users", ["github_user_id"], unique=True)
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    op.create_table(
        "organization_members",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("role", sa.String(32), nullable=False, server_default="member"),
        *_ts_cols(),
        sa.UniqueConstraint("organization_id", "user_id", name="org_user"),
    )
    op.create_index(
        "ix_org_members_org_user", "organization_members", ["organization_id", "user_id"]
    )
    op.create_index("ix_organization_members_user_id", "organization_members", ["user_id"])

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
        *_ts_cols(),
        sa.UniqueConstraint("token_hash", name="uq_user_sessions_token_hash"),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_index("ix_user_sessions_token_hash", "user_sessions", ["token_hash"], unique=True)

    op.create_table(
        "repository_installations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(32), nullable=False, server_default="github"),
        sa.Column("provider_installation_id", sa.String(128), nullable=False),
        sa.Column("account_login", sa.String(200), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        *_ts_cols(),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("provider", "provider_installation_id", name="provider_install"),
    )
    op.create_index("ix_repo_installations_org", "repository_installations", ["organization_id"])

    op.create_table(
        "repositories",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "installation_id",
            sa.Uuid(),
            sa.ForeignKey("repository_installations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("provider", sa.String(32), nullable=False, server_default="github"),
        sa.Column("provider_repo_id", sa.String(128), nullable=False),
        sa.Column("owner", sa.String(200), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("full_name", sa.String(401), nullable=False),
        sa.Column("clone_url", sa.String(500), nullable=True),
        sa.Column("default_branch", sa.String(255), nullable=False, server_default="main"),
        sa.Column("visibility", sa.String(32), nullable=False, server_default="private"),
        sa.Column("last_indexed_commit", sa.String(64), nullable=True),
        sa.Column("index_status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("index_coverage", _json(), nullable=False),
        *_ts_cols(),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "provider", "provider_repo_id", name="org_repo"),
    )
    op.create_index(
        "ix_repositories_org_full_name", "repositories", ["organization_id", "full_name"]
    )

    op.create_table(
        "agents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("client_type", sa.String(100), nullable=False, server_default="mcp"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_ts_cols(),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_agents_org_name", "agents", ["organization_id", "name"])

    op.create_table(
        "agent_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column(
            "repository_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("branch_name", sa.String(255), nullable=True),
        sa.Column("commit_sha", sa.String(64), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        *_ts_cols(),
    )
    op.create_index(
        "ix_agent_sessions_org_agent", "agent_sessions", ["organization_id", "agent_id"]
    )

    op.create_table(
        "api_credentials",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("key_prefix", sa.String(16), nullable=False),
        sa.Column("key_hash", sa.String(64), nullable=False),
        sa.Column("scopes", _json(), nullable=False),
        sa.Column("allowed_repository_ids", _json(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        *_ts_cols(),
        sa.UniqueConstraint("key_prefix", name="uq_api_credentials_key_prefix"),
    )
    op.create_index(
        "ix_api_credentials_org_agent", "api_credentials", ["organization_id", "agent_id"]
    )
    op.create_index("ix_api_credentials_key_prefix", "api_credentials", ["key_prefix"], unique=True)

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("actor_type", sa.String(32), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("resource_type", sa.String(64), nullable=False),
        sa.Column("resource_id", sa.String(128), nullable=True),
        sa.Column("metadata_json", _json(), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_audit_events_org_created", "audit_events", ["organization_id", "created_at"]
    )

    # --- Code graph ---
    op.create_table(
        "branches",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("latest_commit_sha", sa.String(64), nullable=True),
        sa.Column("last_indexed_commit_sha", sa.String(64), nullable=True),
        sa.Column("sync_status", sa.String(32), nullable=False, server_default="pending"),
        *_ts_cols(),
        sa.UniqueConstraint("repository_id", "name", name="repo_branch_name"),
    )
    op.create_index("ix_branches_org_repo", "branches", ["organization_id", "repository_id"])

    op.create_table(
        "commits",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sha", sa.String(64), nullable=False),
        sa.Column("parent_shas", _json(), nullable=False),
        sa.Column("author_name", sa.String(200), nullable=True),
        sa.Column("author_email", sa.String(320), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("changed_files", _json(), nullable=False),
        sa.Column("processing_status", sa.String(32), nullable=False, server_default="pending"),
        *_ts_cols(),
        sa.UniqueConstraint("repository_id", "sha", name="repo_commit_sha"),
    )
    op.create_index("ix_commits_org_repo", "commits", ["organization_id", "repository_id"])

    op.create_table(
        "code_entities",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("commit_sha", sa.String(64), nullable=False),
        sa.Column("stable_key", sa.String(512), nullable=False),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("language", sa.String(32), nullable=False, server_default="typescript"),
        sa.Column("file_path", sa.String(1024), nullable=False),
        sa.Column("symbol_name", sa.String(512), nullable=True),
        sa.Column("start_line", sa.Integer(), nullable=True),
        sa.Column("end_line", sa.Integer(), nullable=True),
        sa.Column("signature", sa.Text(), nullable=True),
        sa.Column("metadata_json", _json(), nullable=False),
        *_ts_cols(),
        sa.UniqueConstraint("repository_id", "commit_sha", "stable_key", name="repo_commit_entity"),
    )
    op.create_index(
        "ix_code_entities_org_repo_path",
        "code_entities",
        ["organization_id", "repository_id", "file_path"],
    )

    op.create_table(
        "dependency_edges",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("commit_sha", sa.String(64), nullable=False),
        sa.Column(
            "source_entity_id",
            sa.Uuid(),
            sa.ForeignKey("code_entities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "target_entity_id",
            sa.Uuid(),
            sa.ForeignKey("code_entities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("edge_type", sa.String(32), nullable=False),
        sa.Column("evidence_source", sa.String(64), nullable=False, server_default="tree_sitter"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="1.0"),
        *_ts_cols(),
    )
    op.create_index(
        "ix_dep_edges_org_repo_commit",
        "dependency_edges",
        ["organization_id", "repository_id", "commit_sha"],
    )
    op.create_index("ix_dep_edges_source", "dependency_edges", ["source_entity_id"])
    op.create_index("ix_dep_edges_target", "dependency_edges", ["target_entity_id"])

    op.create_table(
        "change_sets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("commit_sha", sa.String(64), nullable=False),
        sa.Column("parent_sha", sa.String(64), nullable=True),
        sa.Column("changed_file_paths", _json(), nullable=False),
        sa.Column("changed_entity_ids", _json(), nullable=False),
        *_ts_cols(),
    )
    op.create_index(
        "ix_change_sets_org_repo_commit",
        "change_sets",
        ["organization_id", "repository_id", "commit_sha"],
    )

    op.create_table(
        "impact_results",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "change_set_id",
            sa.Uuid(),
            sa.ForeignKey("change_sets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("commit_sha", sa.String(64), nullable=False),
        sa.Column(
            "affected_entity_id",
            sa.Uuid(),
            sa.ForeignKey("code_entities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("evidence_path", _json(), nullable=False),
        sa.Column("severity", sa.String(32), nullable=False, server_default="warning"),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_by_id", sa.Uuid(), nullable=True),
        *_ts_cols(),
    )
    op.create_index(
        "ix_impact_results_org_repo",
        "impact_results",
        ["organization_id", "repository_id", "commit_sha"],
    )

    op.create_table(
        "task_entity_links",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "entity_id",
            sa.Uuid(),
            sa.ForeignKey("code_entities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("task_id", sa.String(128), nullable=False),
        sa.Column(
            "agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        *_ts_cols(),
    )
    op.create_index(
        "ix_task_entity_links_org_repo_task",
        "task_entity_links",
        ["organization_id", "repository_id", "task_id"],
    )

    # --- Context & checkpoints ---
    op.create_table(
        "context_records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "branch_id", sa.Uuid(), sa.ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("context_type", sa.String(40), nullable=False),
        sa.Column("title", sa.String(300), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("structured_payload", _json(), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("source_reference", sa.String(512), nullable=False),
        sa.Column(
            "verification_status", sa.String(32), nullable=False, server_default="unverified"
        ),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("valid_from_commit", sa.String(64), nullable=True),
        sa.Column("invalidated_by_commit", sa.String(64), nullable=True),
        sa.Column(
            "supersedes_id",
            sa.Uuid(),
            sa.ForeignKey("context_records.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("scope", sa.String(32), nullable=False, server_default="shared"),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_by_agent_id",
            sa.Uuid(),
            sa.ForeignKey("agents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_ts_cols(),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_context_records_org_repo_branch",
        "context_records",
        ["organization_id", "repository_id", "branch_id"],
    )

    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            """
            ALTER TABLE context_records
            ADD COLUMN search_vector tsvector
            GENERATED ALWAYS AS (
                to_tsvector('english', coalesce(title, '') || ' ' || coalesce(content, ''))
            ) STORED
            """
        )
        op.execute(
            "CREATE INDEX ix_context_records_search_vector "
            "ON context_records USING GIN (search_vector)"
        )

    op.create_table(
        "context_conflicts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "record_a_id",
            sa.Uuid(),
            sa.ForeignKey("context_records.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "record_b_id",
            sa.Uuid(),
            sa.ForeignKey("context_records.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="open"),
        sa.Column(
            "resolved_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        *_ts_cols(),
    )
    op.create_index(
        "ix_context_conflicts_org_repo", "context_conflicts", ["organization_id", "repository_id"]
    )

    op.create_table(
        "context_entity_links",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "context_record_id",
            sa.Uuid(),
            sa.ForeignKey("context_records.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "entity_id",
            sa.Uuid(),
            sa.ForeignKey("code_entities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.UniqueConstraint("context_record_id", "entity_id", name="context_entity"),
    )
    op.create_index("ix_context_entity_links_org", "context_entity_links", ["organization_id"])

    op.create_table(
        "checkpoints",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "branch_id", sa.Uuid(), sa.ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("commit_sha", sa.String(64), nullable=True),
        sa.Column("task_id", sa.String(128), nullable=False),
        sa.Column("working_tree_dirty", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "developer_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column(
            "agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("agent_sessions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("task_title", sa.String(300), nullable=False),
        sa.Column("task_objective", sa.Text(), nullable=False),
        sa.Column("completed_work", _json(), nullable=False),
        sa.Column("modified_files", _json(), nullable=False),
        sa.Column("modified_symbols", _json(), nullable=False),
        sa.Column("decisions", _json(), nullable=False),
        sa.Column("blockers", _json(), nullable=False),
        sa.Column("unresolved_questions", _json(), nullable=False),
        sa.Column("dependencies", _json(), nullable=False),
        sa.Column("next_steps", _json(), nullable=False),
        sa.Column("checkpoint_status", sa.String(32), nullable=False, server_default="active"),
        sa.Column(
            "supersedes_id",
            sa.Uuid(),
            sa.ForeignKey("checkpoints.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_ts_cols(),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_checkpoints_org_repo_task",
        "checkpoints",
        ["organization_id", "repository_id", "task_id", "created_at"],
    )

    op.create_table(
        "checkpoint_entity_links",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "checkpoint_id",
            sa.Uuid(),
            sa.ForeignKey("checkpoints.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "entity_id",
            sa.Uuid(),
            sa.ForeignKey("code_entities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.UniqueConstraint("checkpoint_id", "entity_id", name="checkpoint_entity"),
    )
    op.create_index(
        "ix_checkpoint_entity_links_org", "checkpoint_entity_links", ["organization_id"]
    )

    # --- Ops & analytics ---
    op.create_table(
        "webhook_deliveries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("provider", sa.String(32), nullable=False, server_default="github"),
        sa.Column("delivery_id", sa.String(128), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="received"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        *_ts_cols(),
        sa.UniqueConstraint("provider", "delivery_id", name="provider_delivery"),
    )
    op.create_index(
        "ix_webhook_deliveries_org_status", "webhook_deliveries", ["organization_id", "status"]
    )

    op.create_table(
        "indexing_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("branch_name", sa.String(255), nullable=False),
        sa.Column("commit_sha", sa.String(64), nullable=False),
        sa.Column("job_type", sa.String(32), nullable=False, server_default="full_index"),
        sa.Column("idempotency_key", sa.String(255), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("run_after", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_category", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("payload_json", _json(), nullable=False),
        *_ts_cols(),
        sa.UniqueConstraint("idempotency_key", name="idempotency_key"),
    )
    op.create_index("ix_indexing_jobs_status_run_after", "indexing_jobs", ["status", "run_after"])
    op.create_index(
        "ix_indexing_jobs_org_repo", "indexing_jobs", ["organization_id", "repository_id"]
    )

    op.create_table(
        "retrieval_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Uuid(),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("branch_name", sa.String(255), nullable=True),
        sa.Column("commit_sha", sa.String(64), nullable=True),
        sa.Column(
            "agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("agent_sessions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("request_id", sa.String(64), nullable=False),
        sa.Column("package_version", sa.String(64), nullable=True),
        sa.Column("candidate_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("selected_record_ids", _json(), nullable=False),
        sa.Column("estimated_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("actual_tokens", sa.Integer(), nullable=True),
        sa.Column("cache_hit", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_retrieval_events_org_repo_created",
        "retrieval_events",
        ["organization_id", "repository_id", "created_at"],
    )


def downgrade() -> None:
    tables = [
        "retrieval_events",
        "indexing_jobs",
        "webhook_deliveries",
        "checkpoint_entity_links",
        "checkpoints",
        "context_entity_links",
        "context_conflicts",
        "context_records",
        "task_entity_links",
        "impact_results",
        "change_sets",
        "dependency_edges",
        "code_entities",
        "commits",
        "branches",
        "audit_events",
        "api_credentials",
        "agent_sessions",
        "agents",
        "repositories",
        "repository_installations",
        "user_sessions",
        "organization_members",
        "users",
        "organizations",
    ]
    for table in tables:
        op.drop_table(table)
