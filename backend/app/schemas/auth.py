from uuid import UUID

from pydantic import BaseModel

from app.models.enums import MemberRole


class OrgMembershipSummary(BaseModel):
    organization_id: UUID
    name: str
    slug: str
    role: MemberRole


class ActorResponse(BaseModel):
    kind: str
    user_id: UUID | None = None
    agent_id: UUID | None = None
    username: str | None = None
    display_name: str | None = None
    avatar_url: str | None = None
    organizations: list[OrgMembershipSummary] = []
    scopes: list[str] = []


class LogoutResponse(BaseModel):
    logged_out: bool = True


class AuthProvidersResponse(BaseModel):
    github_oauth_enabled: bool
    dev_login_enabled: bool
