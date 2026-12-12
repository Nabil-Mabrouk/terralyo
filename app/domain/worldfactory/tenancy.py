"""Tenant resolution and access guard.

The chassis knows users (integer id, global role). World Factory adds tenants:
each user gets a personal tenant (owner) on first access. Every World Factory
query is filtered by the resolved tenant id — never by a client-supplied one.
"""

from dataclasses import dataclass

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth.dependencies import get_current_user, role_rank
from app.core.database import get_db
from app.core.models import User
from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.errors import WFError
from app.domain.worldfactory.models import Membership, Tenant

WRITE_ROLES = {"owner", "editor"}


@dataclass(frozen=True)
class WFContext:
    user_id: int
    tenant_id: str
    role: str  # owner | editor | viewer

    @property
    def can_write(self) -> bool:
        return self.role in WRITE_ROLES


async def personal_tenant(db: AsyncSession, user: User) -> tuple[Tenant, str]:
    # Read the id once: a rollback would expire `user` and a later attribute
    # access would lazy-load outside the async context (MissingGreenlet).
    user_id = user.id
    query = select(Tenant).where(Tenant.personal_user_id == user_id)
    tenant = (await db.execute(query)).scalar_one_or_none()
    if tenant is None:
        try:
            # Savepoint: a concurrent first request (the studio page fires
            # several) may create the tenant at the same time.
            async with db.begin_nested():
                tenant = Tenant(name=f"user-{user_id}", personal_user_id=user_id)
                db.add(tenant)
                await db.flush()
                db.add(Membership(tenant_id=tenant.id, user_id=user_id, role="owner"))
            await db.commit()
        except IntegrityError:
            tenant = (await db.execute(query)).scalar_one()
    role = (
        await db.execute(
            select(Membership.role).where(
                Membership.tenant_id == tenant.id, Membership.user_id == user_id
            )
        )
    ).scalar_one_or_none()
    if role is None:
        raise WFError(403, "forbidden", "no membership in tenant")
    return tenant, role


def check_role_allowed(user: User) -> None:
    minimum = get_wf_settings().min_role
    if role_rank(user.role) < role_rank(minimum):
        raise WFError(403, "forbidden", "World Factory is not available for this account yet")


async def get_wf_context(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> WFContext:
    check_role_allowed(user)
    tenant, role = await personal_tenant(db, user)
    return WFContext(user_id=user.id, tenant_id=tenant.id, role=role)


def require_write(ctx: WFContext) -> None:
    if not ctx.can_write:
        raise WFError(403, "forbidden", "read-only membership")
