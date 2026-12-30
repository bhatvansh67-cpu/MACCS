from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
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

from app.models.base import (
    Base,
    JSONType,
    SoftDeleteMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)
from app.models.enums import ContextType, SourceType, VerificationStatus


class ContextRecord(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "context_records"
    __table_args__ = (
        Index(
            "ix_context_records_org_repo_branch",
            "organization_id",
            "repository_id",
            "branch_id",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
    )
    context_type: Mapped[ContextType] = mapped_column(
        Enum(ContextType, native_enum=False, length=40), nullable=False
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    structured_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    source_type: Mapped[SourceType] = mapped_column(
        Enum(SourceType, native_enum=False, length=32), nullable=False
    )
    source_reference: Mapped[str] = mapped_column(String(512), nullable=False)
    # Intrinsic truth status; commit-relative freshness is computed dynamically or per commit.
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, native_enum=False, length=32),
        nullable=False,
        default=VerificationStatus.UNVERIFIED,
    )
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    valid_from_commit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    invalidated_by_commit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    supersedes_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("context_records.id", ondelete="SET NULL"), nullable=True
    )
    scope: Mapped[str] = mapped_column(String(32), nullable=False, default="shared")
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by_agent_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
    )
    # NOTE: PostgreSQL baseline migration adds generated `search_vector tsvector` + GIN index.


class ContextConflict(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "context_conflicts"
    __table_args__ = (Index("ix_context_conflicts_org_repo", "organization_id", "repository_id"),)

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    record_a_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("context_records.id", ondelete="CASCADE"), nullable=False
    )
    record_b_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("context_records.id", ondelete="CASCADE"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    resolved_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ContextEntityLink(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "context_entity_links"
    __table_args__ = (
        UniqueConstraint("context_record_id", "entity_id", name="context_entity"),
        Index("ix_context_entity_links_org", "organization_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    context_record_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("context_records.id", ondelete="CASCADE"), nullable=False
    )
    entity_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("code_entities.id", ondelete="CASCADE"), nullable=False
    )


class Checkpoint(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "checkpoints"
    __table_args__ = (
        Index(
            "ix_checkpoints_org_repo_task",
            "organization_id",
            "repository_id",
            "task_id",
            "created_at",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
    )
    commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    task_id: Mapped[str] = mapped_column(String(128), nullable=False)
    working_tree_dirty: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    developer_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    agent_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
    )
    session_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("agent_sessions.id", ondelete="SET NULL"), nullable=True
    )
    task_title: Mapped[str] = mapped_column(String(300), nullable=False)
    task_objective: Mapped[str] = mapped_column(Text, nullable=False)
    completed_work: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)
    modified_files: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)
    modified_symbols: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)
    decisions: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)
    blockers: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)
    unresolved_questions: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)
    dependencies: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)
    next_steps: Mapped[list[Any]] = mapped_column(JSONType, nullable=False, default=list)
    checkpoint_status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    supersedes_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("checkpoints.id", ondelete="SET NULL"), nullable=True
    )


class CheckpointEntityLink(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "checkpoint_entity_links"
    __table_args__ = (
        UniqueConstraint("checkpoint_id", "entity_id", name="checkpoint_entity"),
        Index("ix_checkpoint_entity_links_org", "organization_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    checkpoint_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("checkpoints.id", ondelete="CASCADE"), nullable=False
    )
    entity_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("code_entities.id", ondelete="CASCADE"), nullable=False
    )


class ContextEmbedding(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "context_embeddings"
    __table_args__ = (
        UniqueConstraint("context_record_id", "model", name="uq_context_embedding_record_model"),
        Index("ix_context_embeddings_org_repo", "organization_id", "repository_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    context_record_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("context_records.id", ondelete="CASCADE"), nullable=False
    )
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    vector_json: Mapped[list[float]] = mapped_column(JSONType, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
