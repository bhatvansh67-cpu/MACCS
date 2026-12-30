from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import EdgeType, EntityType


class Branch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "branches"
    __table_args__ = (
        UniqueConstraint("repository_id", "name", name="repo_branch_name"),
        Index("ix_branches_org_repo", "organization_id", "repository_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    latest_commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_indexed_commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sync_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")


class Commit(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "commits"
    __table_args__ = (
        UniqueConstraint("repository_id", "sha", name="repo_commit_sha"),
        Index("ix_commits_org_repo", "organization_id", "repository_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    sha: Mapped[str] = mapped_column(String(64), nullable=False)
    parent_shas: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)
    author_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    author_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    changed_files: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")


class CodeEntity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "code_entities"
    __table_args__ = (
        UniqueConstraint("repository_id", "commit_sha", "stable_key", name="repo_commit_entity"),
        Index("ix_code_entities_org_repo_path", "organization_id", "repository_id", "file_path"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    commit_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    stable_key: Mapped[str] = mapped_column(String(512), nullable=False)
    entity_type: Mapped[EntityType] = mapped_column(
        Enum(EntityType, native_enum=False, length=32), nullable=False
    )
    language: Mapped[str] = mapped_column(String(32), nullable=False, default="typescript")
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    symbol_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    start_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    signature: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)


class DependencyEdge(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "dependency_edges"
    __table_args__ = (
        Index("ix_dep_edges_org_repo_commit", "organization_id", "repository_id", "commit_sha"),
        Index("ix_dep_edges_source", "source_entity_id"),
        Index("ix_dep_edges_target", "target_entity_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    commit_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    source_entity_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("code_entities.id", ondelete="CASCADE"), nullable=False
    )
    target_entity_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("code_entities.id", ondelete="CASCADE"), nullable=False
    )
    edge_type: Mapped[EdgeType] = mapped_column(
        Enum(EdgeType, native_enum=False, length=32), nullable=False
    )
    evidence_source: Mapped[str] = mapped_column(String(64), nullable=False, default="tree_sitter")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)


class ChangeSet(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "change_sets"
    __table_args__ = (
        Index("ix_change_sets_org_repo_commit", "organization_id", "repository_id", "commit_sha"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    commit_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    parent_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    changed_file_paths: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)
    changed_entity_ids: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)


class ImpactResult(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "impact_results"
    __table_args__ = (
        Index("ix_impact_results_org_repo", "organization_id", "repository_id", "commit_sha"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    change_set_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("change_sets.id", ondelete="CASCADE"), nullable=False
    )
    commit_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    affected_entity_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("code_entities.id", ondelete="CASCADE"), nullable=False
    )
    evidence_path: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="warning")
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_by_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)


class TaskEntityLink(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "task_entity_links"
    __table_args__ = (
        Index("ix_task_entity_links_org_repo_task", "organization_id", "repository_id", "task_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    entity_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("code_entities.id", ondelete="CASCADE"), nullable=False
    )
    task_id: Mapped[str] = mapped_column(String(128), nullable=False)
    agent_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
    )
    user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class ImpactAcknowledgement(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "impact_acknowledgements"
    __table_args__ = (
        Index(
            "ix_impact_acks_org_repo_impact",
            "organization_id",
            "repository_id",
            "impact_result_id",
        ),
        Index("ix_impact_acks_agent_task", "impact_result_id", "actor_agent_id", "task_id"),
        Index("ix_impact_acks_user_task", "impact_result_id", "actor_user_id", "task_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    impact_result_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("impact_results.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    actor_agent_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("agents.id", ondelete="CASCADE"), nullable=True
    )
    task_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    acknowledged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
