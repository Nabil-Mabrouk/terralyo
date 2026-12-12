"""Idempotency-Key for mutations: same key + same body → same response;
same key + different body → 409."""

from typing import Any, Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.worldfactory import protocol
from app.domain.worldfactory.errors import WFError, conflict
from app.domain.worldfactory.models import IdempotencyKey
from app.domain.worldfactory.tenancy import WFContext


async def idempotent(db: AsyncSession, ctx: WFContext, route: str, key: str | None, body: Any,
                     action: Callable[[], Awaitable[dict]], status_code: int = 202) -> tuple[dict, int]:
    if not key or len(key) > 200:
        raise WFError(400, "idempotency_key_required", "Idempotency-Key header (1-200 chars)")
    request_hash = protocol.canonical_hash(body)

    async def lookup() -> IdempotencyKey | None:
        return (
            await db.execute(select(IdempotencyKey).where(
                IdempotencyKey.tenant_id == ctx.tenant_id, IdempotencyKey.user_id == ctx.user_id,
                IdempotencyKey.route == route, IdempotencyKey.key == key))
        ).scalar_one_or_none()

    def replay(record: IdempotencyKey) -> tuple[dict, int]:
        if record.request_hash != request_hash:
            raise conflict("idempotency_key_reused", "key already used with a different body")
        return record.response, record.status_code

    existing = await lookup()
    if existing is not None:
        return replay(existing)
    response = await action()  # stages its work; committed below with the key
    db.add(IdempotencyKey(tenant_id=ctx.tenant_id, user_id=ctx.user_id, route=route, key=key,
                          request_hash=request_hash, response=response, status_code=status_code))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = await lookup()
        if existing is not None:
            return replay(existing)
        raise
    return response, status_code
