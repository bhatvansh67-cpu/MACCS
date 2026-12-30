"""Centralized app-layer AuthZ — single source of truth for tenant & repo isolation."""

from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

from app.models.enums import MemberRole


class AuthorizationError(Exception):
    """Raised when an actor lacks tenant, repository, or scope permission."""


@dataclass(frozen=True)
class ActorContext:
    kind: Literal["user", "agent"]
    user_id: UUID | None = None
    agent_id: UUID | None = None
    api_credential_id: UUID | None = None
    # Users: {org_id: MemberRole}. Agents: populated with their single owning org.
    org_roles: dict[UUID, MemberRole] = field(default_factory=dict)
    # Agents only: optional allowlist of repo IDs (None = all repos in owning org).
    allowed_repository_ids: frozenset[UUID] | None = None
    # Agents only: granted capability scopes (e.g. "context:read", "repo:read").
    scopes: frozenset[str] = field(default_factory=frozenset)

    def member_org_ids(self) -> frozenset[UUID]:
        return frozenset(self.org_roles.keys())


def require_org_member(actor: ActorContext, organization_id: UUID) -> None:
    if organization_id not in actor.org_roles:
        raise AuthorizationError("Not authorized for this organization")


def require_org_admin(actor: ActorContext, organization_id: UUID) -> None:
    if actor.kind != "user":
        raise AuthorizationError("Only organization admins may perform this action")
    role = actor.org_roles.get(organization_id)
    if role not in (MemberRole.OWNER, MemberRole.ADMIN):
        raise AuthorizationError("Organization admin role required")


def require_repo_access(
    actor: ActorContext,
    organization_id: UUID,
    repository_id: UUID,
    *,
    required_scope: str | None = None,
) -> None:
    require_org_member(actor, organization_id)
    if actor.kind == "agent":
        if (
            actor.allowed_repository_ids is not None
            and repository_id not in actor.allowed_repository_ids
        ):
            raise AuthorizationError("Agent key is not scoped to this repository")
        if required_scope and required_scope not in actor.scopes and "*" not in actor.scopes:
            raise AuthorizationError(f"Missing required scope: {required_scope}")


def require_scope(actor: ActorContext, scope: str) -> None:
    if actor.kind == "user":
        return
    if scope not in actor.scopes and "*" not in actor.scopes:
        raise AuthorizationError(f"Missing required scope: {scope}")
