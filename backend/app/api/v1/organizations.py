from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_actor, record_audit
from app.core.database import get_db
from app.core.permissions import ActorContext, require_org_admin, require_org_member
from app.models.enums import MemberRole
from app.models.identity import Organization, OrganizationMember, User
from app.schemas.common import Page
from app.schemas.organizations import (
    MemberAddRequest,
    MemberResponse,
    OrganizationCreate,
    OrganizationResponse,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.post("", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
async def create_organization(
    payload: OrganizationCreate,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> OrganizationResponse:
    if actor.kind != "user" or actor.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only users can create organizations"
        )
    existing = (
        await db.execute(select(Organization).where(Organization.slug == payload.slug))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Organization slug already exists"
        )

    org = Organization(name=payload.name, slug=payload.slug)
    db.add(org)
    await db.flush()
    db.add(
        OrganizationMember(
            organization_id=org.id,
            user_id=actor.user_id,
            role=MemberRole.OWNER,
        )
    )
    await record_audit(
        db,
        organization_id=org.id,
        actor=actor,
        action="organization.created",
        resource_type="organization",
        resource_id=str(org.id),
    )
    await db.commit()
    await db.refresh(org)
    return OrganizationResponse.model_validate(org)


@router.get("", response_model=Page[OrganizationResponse])
async def list_organizations(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> Page[OrganizationResponse]:
    org_ids = actor.member_org_ids()
    if not org_ids:
        return Page(items=[], total=0, limit=limit, offset=offset)

    base = select(Organization).where(
        Organization.id.in_(org_ids), Organization.deleted_at.is_(None)
    )
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        (
            await db.execute(
                base.order_by(Organization.created_at.desc()).limit(limit).offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return Page(
        items=[OrganizationResponse.model_validate(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.get("/{organization_id}", response_model=OrganizationResponse)
async def get_organization(
    organization_id: UUID,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> OrganizationResponse:
    require_org_member(actor, organization_id)
    org = (
        await db.execute(
            select(Organization).where(
                Organization.id == organization_id, Organization.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    return OrganizationResponse.model_validate(org)


@router.post(
    "/{organization_id}/members",
    response_model=MemberResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_member(
    organization_id: UUID,
    payload: MemberAddRequest,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> MemberResponse:
    require_org_admin(actor, organization_id)
    user = (
        await db.execute(select(User).where(User.id == payload.user_id, User.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    existing = (
        await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == payload.user_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User is already a member")

    member = OrganizationMember(
        organization_id=organization_id,
        user_id=payload.user_id,
        role=payload.role,
    )
    db.add(member)
    await record_audit(
        db,
        organization_id=organization_id,
        actor=actor,
        action="organization.member_added",
        resource_type="organization_member",
        resource_id=str(payload.user_id),
        metadata={"role": str(payload.role)},
    )
    await db.commit()
    await db.refresh(member)
    return MemberResponse.model_validate(member)
