"""World Factory HTTP API — prefix /api/wf/v1 (chassis convention /api/<name>/).

Auth: chassis Bearer access token on every route except health, including
SSE and blobs (the client reads SSE with fetch, since EventSource cannot send
an Authorization header). Every lookup is tenant-scoped server side.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from fastapi import APIRouter, Body, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal, get_db
from app.core.models import User
from app.domain.worldfactory import (
    catalogue,
    diagnostics,
    edits,
    enrich,
    history,
    journal,
    ledger,
    play,
    qa,
    remote,
    worlds,
)
from app.domain.worldfactory.blobs import read_authorized_blob
from app.domain.worldfactory.geo import aoi, fetch, geocode
from app.domain.worldfactory.geo.limits import geocode_limiter as geo_limiter
from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.errors import WFError, WFRoute, not_found
from app.domain.worldfactory.idempotency import idempotent
from app.domain.worldfactory.models import Event, Membership, Run, Task, Worker, World, utcnow
from app.domain.worldfactory.runs import command_run, run_wire
from app.domain.worldfactory.tenancy import (
    WFContext,
    check_role_allowed,
    get_wf_context,
    require_write,
)

T = TypeVar("T")

router = APIRouter(prefix="/api/wf/v1", tags=["worldfactory"], route_class=WFRoute)


@router.get("/health")
async def health(db: AsyncSession = Depends(get_db)) -> dict:
    """Readiness of the World Factory domain (does not depend on any provider)."""
    await db.execute(text("SELECT 1"))
    await db.execute(select(World.id).limit(1))  # domain migrations applied
    from app.domain.worldfactory.planner import proxy

    return {"status": "ok",
            "external_models": "llm-proxy" if proxy.configured() else "disabled",
            "budget_mode": "CAPPED" if proxy.configured() else "LOCAL_ONLY"}


@router.get("/me")
async def me(ctx: WFContext = Depends(get_wf_context)) -> dict:
    return {"tenant_id": ctx.tenant_id, "role": ctx.role, "can_write": ctx.can_write}


# -------------------------------------------------------------------- agent (M7)

@router.get("/ai/status")
async def ai_status(ctx: WFContext = Depends(get_wf_context),
                    db: AsyncSession = Depends(get_db)) -> dict:
    """llm-proxy: configured, allowed models with their published prices (synced
    into dated rate cards), the project key's spend and budget, and the caps."""
    from app.domain.worldfactory.planner import proxy

    require_write(ctx)
    status = await proxy.status(db)
    await db.commit()
    settings = get_wf_settings()
    return {**status, "default_model": settings.agent_model or None,
            "run_budget_max": settings.run_budget_max, "currency": "USD",
            "tenant_budget_cap": settings.tenant_budget_cap,
            "local_interpreter": "local-rules/brief-fr@1"}


@router.get("/skills")
async def list_skills(ctx: WFContext = Depends(get_wf_context)) -> dict:
    """Approved skills (D033): the only steps a plan may contain."""
    from app.domain.worldfactory.planner import skills

    return {"items": list(skills.manifests().values())}


# --------------------------------------------------------------------- geocode

@router.post("/geocode")
async def geocode_address(body: dict[str, Any] = Body(...),
                          ctx: WFContext = Depends(get_wf_context)) -> dict:
    """Address -> candidates (IGN Géoplateforme). Never chooses the point.

    Not idempotent-cached on purpose: the address is not stored, only sent to
    the geocoder. Bounded per tenant (the provider allows 50 req/s per IP for
    the whole fleet server).
    """
    require_write(ctx)
    query = body.get("q")
    limit = body.get("limit", 5)
    if not isinstance(query, str) or not isinstance(limit, int) or isinstance(limit, bool):
        raise WFError(422, "validation_error", "q (texte) et limit (entier) attendus")
    geo_limiter.check(ctx.tenant_id)
    try:
        result = await geocode.search(query, limit)
    except geocode.GeocodeError as exc:
        raise WFError(422, "invalid_query", str(exc)) from exc
    except fetch.GeoUnavailable as exc:
        raise WFError(503, "geo_unavailable", "le service de géocodage ne répond pas",
                      {"source_id": exc.source_id, "reason": exc.reason,
                       "retryable": exc.retryable, "fallback": "point saisi à la main"}) from exc
    west, south, east, north = aoi.coverage()
    for item in result["candidates"]:
        loc = item["location"]
        item["covered"] = (west <= loc["longitude"] <= east and south <= loc["latitude"] <= north)
    return result


# ---------------------------------------------------------------------- worlds

@router.post("/worlds", status_code=202)
async def create_world(
    body: dict[str, Any] = Body(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: WFContext = Depends(get_wf_context),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    require_write(ctx)
    response, status_code = await idempotent(
        db, ctx, "POST /worlds", idempotency_key, body,
        lambda: worlds.create_world(db, ctx, body))
    return JSONResponse(response, status_code=status_code)


@router.get("/worlds")
async def list_worlds(ctx: WFContext = Depends(get_wf_context),
                      db: AsyncSession = Depends(get_db)) -> dict:
    rows = (
        await db.execute(select(World).where(World.tenant_id == ctx.tenant_id,
                                             World.soft_deleted_at.is_(None))
                         .order_by(World.created_at.desc()).limit(100))
    ).scalars().all()
    return {"items": [worlds.world_wire(w, await worlds.main_branch(db, w)) for w in rows]}


@router.get("/worlds/{world_id}")
async def get_world(world_id: str, ctx: WFContext = Depends(get_wf_context),
                    db: AsyncSession = Depends(get_db)) -> dict:
    world = await worlds.get_world(db, ctx, world_id)
    branch = await worlds.main_branch(db, world)
    return worlds.world_wire(world, branch, await worlds.last_run_id(db, branch))


@router.get("/worlds/{world_id}/branches/{branch_id}/snapshot")
async def get_snapshot(world_id: str, branch_id: str,
                       revision: str | None = Query(default=None, max_length=36),
                       ctx: WFContext = Depends(get_wf_context),
                       db: AsyncSession = Depends(get_db)) -> JSONResponse:
    scene = await worlds.snapshot(db, ctx, world_id, branch_id, revision)
    return JSONResponse(scene, headers={"Cache-Control": "private, no-store"})


@router.get("/worlds/{world_id}/branches/{branch_id}/revisions")
async def get_revisions(world_id: str, branch_id: str,
                        before: int | None = Query(default=None, ge=0),
                        limit: int = Query(default=50, ge=1, le=200),
                        ctx: WFContext = Depends(get_wf_context),
                        db: AsyncSession = Depends(get_db)) -> dict:
    return await worlds.list_revisions(db, ctx, world_id, branch_id, before=before, limit=limit)


@router.get("/worlds/{world_id}/branches/{branch_id}/revisions/{revision_id}/lock")
async def get_revision_lock(world_id: str, branch_id: str, revision_id: str,
                            ctx: WFContext = Depends(get_wf_context),
                            db: AsyncSession = Depends(get_db)) -> dict:
    """Exact pinning of a revision (asset refs -> blob + catalogue manifest hash)."""
    branch = await worlds.get_branch(db, ctx, world_id, branch_id)
    revision = await journal.load_revision(db, ctx.tenant_id, revision_id)
    if revision.branch_id != branch.id:
        raise not_found("revision")
    return await catalogue.lockfile(db, ctx.tenant_id, revision)


@router.post("/worlds/{world_id}/branches/{branch_id}/edits", status_code=202)
async def post_edit(world_id: str, branch_id: str, body: dict[str, Any] = Body(...),
                    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
                    ctx: WFContext = Depends(get_wf_context),
                    db: AsyncSession = Depends(get_db)) -> JSONResponse:
    require_write(ctx)
    response, status_code = await idempotent(
        db, ctx, f"POST /worlds/{world_id}/branches/{branch_id}/edits", idempotency_key, body,
        lambda: edits.create_edit(db, ctx, world_id, branch_id, body))
    return JSONResponse(response, status_code=status_code)


@router.post("/worlds/{world_id}/branches/{branch_id}/rollback", status_code=201)
async def post_rollback(world_id: str, branch_id: str, body: dict[str, Any] = Body(...),
                        idempotency_key: str | None = Header(default=None,
                                                             alias="Idempotency-Key"),
                        ctx: WFContext = Depends(get_wf_context),
                        db: AsyncSession = Depends(get_db)) -> JSONResponse:
    require_write(ctx)
    response, status_code = await idempotent(
        db, ctx, f"POST /worlds/{world_id}/branches/{branch_id}/rollback", idempotency_key,
        body, lambda: history.rollback(db, ctx, world_id, branch_id, body), status_code=201)
    return JSONResponse(response, status_code=status_code)


@router.post("/worlds/{world_id}/branches/{branch_id}/fork", status_code=201)
async def post_fork(world_id: str, branch_id: str, body: dict[str, Any] = Body(...),
                    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
                    ctx: WFContext = Depends(get_wf_context),
                    db: AsyncSession = Depends(get_db)) -> JSONResponse:
    require_write(ctx)
    response, status_code = await idempotent(
        db, ctx, f"POST /worlds/{world_id}/branches/{branch_id}/fork", idempotency_key, body,
        lambda: history.fork(db, ctx, world_id, branch_id, body), status_code=201)
    return JSONResponse(response, status_code=status_code)


# --------------------------------------------------------------------- catalogue

@router.get("/assets")
async def list_assets(query: str | None = Query(default=None, max_length=100),
                      category: str | None = Query(default=None, max_length=100),
                      cursor: str | None = Query(default=None, max_length=36),
                      limit: int = Query(default=50, ge=1, le=200),
                      ctx: WFContext = Depends(get_wf_context),
                      db: AsyncSession = Depends(get_db)) -> dict:
    return await catalogue.list_versions(db, ctx.tenant_id, query=query, category=category,
                                         cursor=cursor, limit=limit)


@router.get("/assets/{asset_id}/versions/{version}")
async def get_asset_version(asset_id: str, version: str,
                            ctx: WFContext = Depends(get_wf_context),
                            db: AsyncSession = Depends(get_db)) -> dict:
    return await catalogue.get_version(db, ctx.tenant_id, asset_id, version)


# ------------------------------------------------------------------------- SSE

def _sse(event: Event) -> str:
    data = json.dumps(journal.event_wire(event), separators=(",", ":"), ensure_ascii=False)
    return f"id: {event.seq}\nevent: world\ndata: {data}\n\n"


def _control(kind: str, **fields: Any) -> str:
    data = json.dumps({"type": kind, **fields}, separators=(",", ":"))
    return f"event: control\ndata: {data}\n\n"


async def _shielded(make: Callable[[], Awaitable[T]]) -> T:
    """Run a DB read so that a client disconnect (task cancellation) cannot cut
    asyncpg mid-protocol: the read finishes and its session closes cleanly,
    instead of a broken connection going back to the pool (the chassis engine
    has no pre-ping) and failing the next, unrelated request."""
    task = asyncio.ensure_future(make())
    task.add_done_callback(lambda t: t.cancelled() or t.exception())  # never "unretrieved"
    return await asyncio.shield(task)


async def _read_events(branch_pk: str, tenant_id: str, cursor: int, limit: int) -> list[Event]:
    async with SessionLocal() as session:
        return list((
            await session.execute(
                select(Event).where(Event.branch_id == branch_pk,
                                    Event.tenant_id == tenant_id, Event.seq > cursor)
                .order_by(Event.seq).limit(limit))
        ).scalars().all())


async def _still_allowed(user_id: int, tenant_id: str) -> bool:
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
        if user is None or not user.is_active:
            return False
        try:
            check_role_allowed(user)
        except WFError:
            return False
        member = (
            await db.execute(select(Membership.id).where(Membership.tenant_id == tenant_id,
                                                         Membership.user_id == user_id))
        ).scalar_one_or_none()
        return member is not None


@router.get("/worlds/{world_id}/branches/{branch_id}/events")
async def stream_events(
    request: Request,
    world_id: str,
    branch_id: str,
    after: int | None = Query(default=None, ge=0),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    ctx: WFContext = Depends(get_wf_context),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    settings = get_wf_settings()
    branch = await worlds.get_branch(db, ctx, world_id, branch_id)
    cursor = after or 0
    if last_event_id is not None:  # Last-Event-ID takes priority (reconnection)
        try:
            cursor = int(last_event_id)
        except ValueError:
            cursor = -1
    head = branch.last_event_seq
    branch_pk, tenant_id, user_id = branch.id, ctx.tenant_id, ctx.user_id
    await db.close()  # never hold a pooled connection for the stream's lifetime

    async def generate():
        nonlocal cursor
        if cursor < 0 or cursor > head:
            yield _control("resync_required", reason="invalid cursor", watermark=head)
            return
        loop = asyncio.get_running_loop()
        last_write = loop.time()
        last_auth = loop.time()
        yield ": connected\n\n"
        while True:
            if await request.is_disconnected():
                return
            rows = await _shielded(
                lambda: _read_events(branch_pk, tenant_id, cursor, settings.sse_batch))
            for event in rows:
                if event.seq != cursor + 1:
                    yield _control("resync_required", reason="gap", watermark=cursor)
                    return
                cursor = event.seq
                yield _sse(event)
                last_write = loop.time()
            if len(rows) == settings.sse_batch:
                continue
            now = loop.time()
            if now - last_auth >= settings.sse_auth_recheck_seconds:
                last_auth = now
                if not await _shielded(lambda: _still_allowed(user_id, tenant_id)):
                    yield _control("unauthorized")
                    return
            if now - last_write >= settings.sse_keepalive_seconds:
                yield ": keepalive\n\n"
                last_write = now
            await asyncio.sleep(settings.sse_poll_seconds)

    return StreamingResponse(generate(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache, no-store",
        "X-Accel-Buffering": "no",
        "Connection": "keep-alive",
    })


# ------------------------------------------------------------------------ runs

async def _tenant_run(db: AsyncSession, ctx: WFContext, run_id: str) -> Run:
    run = (
        await db.execute(select(Run).where(Run.id == run_id, Run.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if run is None:
        raise not_found("run")
    return run


@router.get("/runs/{run_id}")
async def get_run(run_id: str, ctx: WFContext = Depends(get_wf_context),
                  db: AsyncSession = Depends(get_db)) -> dict:
    run = await _tenant_run(db, ctx, run_id)
    tasks = (await db.execute(select(Task).where(Task.run_id == run.id))).scalars().all()
    return run_wire(run, list(tasks))


@router.post("/runs/{run_id}/commands")
async def post_run_command(run_id: str, body: dict[str, Any] = Body(...),
                           ctx: WFContext = Depends(get_wf_context),
                           db: AsyncSession = Depends(get_db)) -> dict:
    require_write(ctx)
    command = body.get("command")
    if command not in ("pause", "resume", "cancel"):
        raise WFError(422, "unknown_command", "command must be pause, resume or cancel")
    run = await _tenant_run(db, ctx, run_id)
    run = await command_run(db, run, command)
    await db.commit()
    tasks = (await db.execute(select(Task).where(Task.run_id == run.id))).scalars().all()
    return run_wire(run, list(tasks))


@router.get("/runs/{run_id}/costs")
async def get_run_costs(run_id: str, ctx: WFContext = Depends(get_wf_context),
                        db: AsyncSession = Depends(get_db)) -> dict:
    run = await _tenant_run(db, ctx, run_id)
    tasks = (await db.execute(select(Task).where(Task.run_id == run.id))).scalars().all()
    return await ledger.run_costs(db, run, {t.id: t.title for t in tasks})


@router.post("/runs/{run_id}/costs/reconcile")
async def post_reconcile(run_id: str, body: dict[str, Any] = Body(...),
                         ctx: WFContext = Depends(get_wf_context),
                         db: AsyncSession = Depends(get_db)) -> dict:
    """Close an `unknown` call with the provider's billed amount (owner only)."""
    if ctx.role != "owner":
        raise WFError(403, "forbidden", "only the tenant owner reconciles costs")
    run = await _tenant_run(db, ctx, run_id)
    call_id = body.get("call_id")
    if not isinstance(call_id, str) or "billed" not in body:
        raise WFError(422, "validation_error", "call_id and billed are required")
    call = await ledger.reconcile(db, ctx.tenant_id, call_id, billed=body["billed"],
                                  provider_request_id=body.get("provider_request_id"),
                                  note=body.get("note"))
    if call.run_id != run.id:
        raise not_found("model call")
    branch = await journal.lock_branch(db, run.branch_id, run.tenant_id)
    await journal.append_event(db, branch, "budget.updated",
                               {"call_id": call.id, "status": call.status,
                                "billed": ledger.fmt(call.billed), "reconciled": True},
                               run_id=run.id, task_id=call.task_id)
    await db.commit()
    tasks = (await db.execute(select(Task).where(Task.run_id == run.id))).scalars().all()
    return await ledger.run_costs(db, run, {t.id: t.title for t in tasks})


@router.post("/worlds/{world_id}/branches/{branch_id}/diagnostics", status_code=202)
async def post_diagnostic(world_id: str, branch_id: str, body: dict[str, Any] = Body(...),
                          ctx: WFContext = Depends(get_wf_context),
                          db: AsyncSession = Depends(get_db)) -> dict:
    require_write(ctx)
    response = await diagnostics.create_diagnostic(db, ctx, world_id, branch_id, body)
    await db.commit()
    return response


@router.post("/worlds/{world_id}/branches/{branch_id}/playable", status_code=202)
async def post_playable(world_id: str, branch_id: str,
                        idempotency_key: str | None = Header(default=None,
                                                             alias="Idempotency-Key"),
                        ctx: WFContext = Depends(get_wf_context),
                        db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Run gameplay setup + play gate on the current work head (M4)."""
    require_write(ctx)
    response, status_code = await idempotent(
        db, ctx, f"POST /worlds/{world_id}/branches/{branch_id}/playable", idempotency_key, {},
        lambda: play.create_playable_run(db, ctx, world_id, branch_id))
    return JSONResponse(response, status_code=status_code)


@router.post("/worlds/{world_id}/branches/{branch_id}/enrich", status_code=202)
async def post_enrich(world_id: str, branch_id: str,
                      idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
                      ctx: WFContext = Depends(get_wf_context),
                      db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Blender enrichment + bounded visual QA + play gate + perf profile (M5)."""
    require_write(ctx)
    response, status_code = await idempotent(
        db, ctx, f"POST /worlds/{world_id}/branches/{branch_id}/enrich", idempotency_key, {},
        lambda: enrich.create_enrich_run(db, ctx, world_id, branch_id))
    return JSONResponse(response, status_code=status_code)


@router.get("/runs/{run_id}/qa")
async def get_run_qa(run_id: str, ctx: WFContext = Depends(get_wf_context),
                     db: AsyncSession = Depends(get_db)) -> dict:
    run = await _tenant_run(db, ctx, run_id)
    return await qa.run_qa(db, ctx.tenant_id, run.id)


@router.get("/worlds/{world_id}/branches/{branch_id}/play-save")
async def get_play_save(world_id: str, branch_id: str, ctx: WFContext = Depends(get_wf_context),
                        db: AsyncSession = Depends(get_db)) -> JSONResponse:
    save = await play.get_save(db, ctx, world_id, branch_id)
    return JSONResponse(save, headers={"Cache-Control": "private, no-store"})


@router.put("/worlds/{world_id}/branches/{branch_id}/play-save")
async def put_play_save(world_id: str, branch_id: str, body: Any = Body(...),
                        ctx: WFContext = Depends(get_wf_context),
                        db: AsyncSession = Depends(get_db)) -> dict:
    # A save is the player's own state, not a world change: viewers may save too.
    save = await play.put_save(db, ctx, world_id, branch_id, body)
    await db.commit()
    return save


@router.get("/workers")
async def list_workers(ctx: WFContext = Depends(get_wf_context),
                       db: AsyncSession = Depends(get_db)) -> dict:
    """Registered worker processes (liveness, capabilities). Studio admins only."""
    settings = get_wf_settings()
    now = utcnow()
    # Server workers (shared) + this tenant's own remote agents only.
    rows = (await db.execute(
        select(Worker).where((Worker.kind == "local") | (Worker.tenant_id == ctx.tenant_id))
        .order_by(Worker.last_seen_at.desc()).limit(20))).scalars().all()
    items = []
    for worker in rows:
        seen = worker.last_seen_at if worker.last_seen_at.tzinfo else \
            worker.last_seen_at.replace(tzinfo=now.tzinfo)
        age = (now - seen).total_seconds()
        stale = worker.status == "active" and age > settings.heartbeat_seconds * 3
        items.append({"worker_id": worker.id, "kind": worker.kind, "label": worker.label,
                      "capabilities": worker.capabilities,
                      "versions": worker.versions, "max_concurrency": worker.max_concurrency,
                      "status": "unresponsive" if stale else worker.status,
                      "last_seen_at": seen.isoformat(), "last_seen_s": round(age, 1)})
    return {"items": items}


@router.post("/worker-tokens", status_code=201)
async def post_worker_token(body: dict[str, Any] = Body(default={}),
                            ctx: WFContext = Depends(get_wf_context),
                            db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Create a remote agent token (owner only). The plaintext is returned once."""
    response = await remote.create_token(db, ctx, body)
    await db.commit()
    return JSONResponse(response, status_code=201, headers={"Cache-Control": "no-store"})


@router.get("/worker-tokens")
async def get_worker_tokens(ctx: WFContext = Depends(get_wf_context),
                            db: AsyncSession = Depends(get_db)) -> dict:
    return await remote.list_tokens(db, ctx)


@router.delete("/worker-tokens/{token_id}")
async def delete_worker_token(token_id: str, ctx: WFContext = Depends(get_wf_context),
                              db: AsyncSession = Depends(get_db)) -> dict:
    response = await remote.revoke_token(db, ctx, token_id)
    await db.commit()
    return response


# ----------------------------------------------------------------------- blobs

@router.get("/blobs/{sha256}")
async def get_blob(sha256: str, request: Request, ctx: WFContext = Depends(get_wf_context),
                   db: AsyncSession = Depends(get_db)) -> Response:
    etag = f'"{sha256}"'
    blob, data = await read_authorized_blob(db, ctx.tenant_id, sha256)
    headers = {
        # Private content, immutable by hash: the authorized browser may cache it.
        "Cache-Control": "private, max-age=31536000, immutable",
        "ETag": etag,
        "X-Content-Type-Options": "nosniff",
    }
    if request.headers.get("If-None-Match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(content=data, media_type=blob.media_type, headers=headers)

