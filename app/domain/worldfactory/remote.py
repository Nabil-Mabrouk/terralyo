"""Remote worker agents (M5): an agent on the user's PC runs Blender and the
browser QA, talking to the API over outbound HTTPS only (no inbound port).

Credential: a worker token `wfw_<id>_<secret>` created by a tenant owner in
the studio; only SHA-256(secret) is stored. A token is bound to ONE tenant,
a set of capabilities and an expiry; it can be revoked at any time. An agent
claims only its tenant's tasks with those capabilities, under the same lease
and fencing token as a local worker: a stale fence cannot heartbeat, upload
or complete anything, and the supervisor re-queues tasks whose lease expired.

What crosses the wire: job specs (approved script name + parameters, or the
cameras of a capture) and, for captures, the snapshot of the revision being
checked and the blobs that snapshot references — nothing else. Uploads are
size-limited, hash-checked and format-checked before being stored; results
are published by the server (jobs.finalize_*), not trusted as such.
"""

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Body, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal, get_db
from app.domain.worldfactory import jobs, journal, qa
from app.domain.worldfactory.blobs import read_blob_bytes
from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.errors import WFError, WFRoute, conflict, not_found, unprocessable
from app.domain.worldfactory.models import Blob, Branch, Run, Task, WorkerToken, World, utcnow
from app.domain.worldfactory.runs import (
    TaskContext,
    _aware,
    claim_task,
    complete_task,
    control_check,
    fail_task,
    report_progress,
    touch_remote_worker,
)
from app.domain.worldfactory.tenancy import WFContext

REMOTE_CAPABILITIES = ("blender", "browser")
AGENT_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,23}$")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,100}$")
TOKEN_RE = re.compile(r"^wfw_([0-9a-f-]{36})_([A-Za-z0-9_-]{20,100})$")
UPLOAD_TYPES = {
    "blender": {"model/gltf-binary", "image/vnd.radiance", "application/x-blender", "image/png"},
    "capture": {"image/jpeg"},
    "perf": set(),
}
VERSION_KEYS = ("agent", "blender", "bundle_sha256", "python", "platform", "browser", "gpu")

router = APIRouter(prefix="/api/wf/v1/remote", tags=["worldfactory-remote"], route_class=WFRoute)


# ---------------------------------------------------------------- tokens

def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


async def create_token(db: AsyncSession, ctx: WFContext, body: dict) -> dict:
    if ctx.role != "owner":
        raise WFError(403, "forbidden", "seul le propriétaire peut créer un jeton de worker")
    label = str(body.get("label") or "PC").strip()[:80] or "PC"
    capabilities = [c for c in (body.get("capabilities") or REMOTE_CAPABILITIES)
                    if c in REMOTE_CAPABILITIES]
    if not capabilities:
        raise unprocessable("invalid_capabilities", "blender et/ou browser")
    secret = secrets.token_urlsafe(32)
    token = WorkerToken(tenant_id=ctx.tenant_id, label=label, secret_sha256=_hash(secret),
                        capabilities=sorted(set(capabilities)), created_by=ctx.user_id,
                        expires_at=utcnow() + timedelta(days=get_wf_settings().worker_token_days))
    db.add(token)
    await db.flush()
    return {**token_wire(token), "token": f"wfw_{token.id}_{secret}",
            "notice": "Copiez ce jeton maintenant : il ne sera plus affiché."}


def token_wire(token: WorkerToken) -> dict:
    now = utcnow()
    expires = _aware(token.expires_at)
    status = "revoked" if token.revoked_at else ("expired" if expires and expires < now
                                                 else "active")
    return {"token_id": token.id, "label": token.label, "capabilities": token.capabilities,
            "status": status, "created_at": token.created_at.isoformat(),
            "expires_at": expires.isoformat() if expires else None,
            "last_used_at": token.last_used_at.isoformat() if token.last_used_at else None}


async def list_tokens(db: AsyncSession, ctx: WFContext) -> dict:
    rows = (await db.execute(select(WorkerToken).where(WorkerToken.tenant_id == ctx.tenant_id)
                             .order_by(WorkerToken.created_at.desc()))).scalars().all()
    return {"items": [token_wire(t) for t in rows]}


async def revoke_token(db: AsyncSession, ctx: WFContext, token_id: str) -> dict:
    if ctx.role != "owner":
        raise WFError(403, "forbidden", "seul le propriétaire peut révoquer un jeton")
    token = await db.get(WorkerToken, token_id)
    if token is None or token.tenant_id != ctx.tenant_id:
        raise not_found("worker token")
    if token.revoked_at is None:
        token.revoked_at = utcnow()
    return token_wire(token)


# ------------------------------------------------------------------ agent auth

@dataclass(frozen=True)
class Agent:
    token_id: str
    tenant_id: str
    capabilities: tuple[str, ...]
    label: str
    worker_id: str


_UNAUTHORIZED = WFError(401, "unauthorized", "jeton de worker invalide, expiré ou révoqué")


async def get_agent(authorization: str | None = Header(default=None),
                    agent_id: str | None = Header(default=None, alias="X-WF-Agent"),
                    db: AsyncSession = Depends(get_db)) -> Agent:
    if not authorization or not authorization.startswith("Bearer "):
        raise _UNAUTHORIZED
    match = TOKEN_RE.match(authorization[7:].strip())
    if match is None:
        raise _UNAUTHORIZED
    token = await db.get(WorkerToken, match.group(1))
    if token is None or not hmac.compare_digest(token.secret_sha256, _hash(match.group(2))):
        raise _UNAUTHORIZED
    now = utcnow()
    if token.revoked_at is not None or (_aware(token.expires_at) or now) < now:
        raise _UNAUTHORIZED
    agent_id = (agent_id or "pc").strip().lower()
    if not AGENT_RE.match(agent_id):
        raise unprocessable("invalid_agent_id", "X-WF-Agent: [a-z0-9-], 24 caractères max")
    last = _aware(token.last_used_at)
    if last is None or (now - last).total_seconds() > 60:
        token.last_used_at = now
        await db.commit()
    return Agent(token_id=token.id, tenant_id=token.tenant_id,
                 capabilities=tuple(token.capabilities or ()), label=token.label,
                 worker_id=f"remote:{token.id[:8]}:{agent_id}")


async def _task_context(db: AsyncSession, agent: Agent, task_id: str, fence: int) -> TaskContext:
    """Rebuild the claim context; the lease checks happen in runs.* (fence + owner)."""
    task = await db.get(Task, task_id)
    if task is None or task.tenant_id != agent.tenant_id:
        raise not_found("task")
    if task.lease_owner != agent.worker_id or task.fence != fence or task.status != "running":
        raise conflict("stale_lease", "task lease is no longer held by this agent")
    run = await db.get(Run, task.run_id)
    world = await db.get(World, run.world_id)
    return TaskContext(task_id=task.id, run_id=run.id, tenant_id=run.tenant_id,
                       world_id=run.world_id, branch_id=run.branch_id, seed=world.seed,
                       handler=task.handler, inputs=dict(task.inputs or {}), fence=task.fence,
                       key=task.key, attempt=task.attempts, timeout_seconds=task.timeout_seconds,
                       worker_id=agent.worker_id,
                       checkpoint=dict(task.checkpoint) if task.checkpoint else None)


def _versions(raw: Any) -> dict:
    if not isinstance(raw, dict):
        return {}
    return {k: str(raw[k])[:120] for k in VERSION_KEYS if k in raw and raw[k] is not None}


# -------------------------------------------------------------------- routes

@router.post("/claim")
async def claim(body: dict[str, Any] = Body(default={}), agent: Agent = Depends(get_agent),
                db: AsyncSession = Depends(get_db)) -> Response:
    offered = body.get("capabilities") or []
    capabilities = sorted({c for c in offered if c in agent.capabilities
                           and c in REMOTE_CAPABILITIES})
    await touch_remote_worker(db, agent.worker_id, tenant_id=agent.tenant_id, label=agent.label,
                              capabilities=capabilities, versions=_versions(body.get("versions")),
                              concurrency=1)
    await db.commit()  # also ends the read transaction before claim_task writes
    if not capabilities:
        return Response(status_code=204)
    ctx = await claim_task(SessionLocal, agent.worker_id, capabilities,
                           tenant_id=agent.tenant_id)
    if ctx is None:
        return Response(status_code=204)
    task = await db.get(Task, ctx.task_id)
    await db.refresh(task)
    try:
        spec = jobs.job_spec(task)
    except WFError as exc:
        await fail_task(SessionLocal, ctx, f"{exc.code}: {exc.message}", retryable=False,
                        worker_id=agent.worker_id)
        return Response(status_code=204)
    return JSONResponse({"task_id": ctx.task_id, "fence": ctx.fence, "title": task.title,
                         "lease_seconds": get_wf_settings().lease_seconds, "spec": spec})


@router.post("/tasks/{task_id}/heartbeat")
async def heartbeat(task_id: str, body: dict[str, Any] = Body(...),
                    agent: Agent = Depends(get_agent),
                    db: AsyncSession = Depends(get_db)) -> dict:
    try:
        ctx = await _task_context(db, agent, task_id, int(body.get("fence", -1)))
    except WFError as exc:
        if exc.code in ("stale_lease", "not_found"):
            return {"state": "lost"}
        raise
    task = await db.get(Task, task_id)
    started = _aware(task.started_at) if task is not None else None
    await db.rollback()  # no read transaction held while other sessions write
    # The server enforces the task timeout: a live agent cannot hold a task forever.
    if started is not None and (utcnow() - started).total_seconds() > ctx.timeout_seconds:
        await fail_task(SessionLocal, ctx, f"timeout after {ctx.timeout_seconds}s (agent)",
                        retryable=True, worker_id=agent.worker_id)
        return {"state": "lost"}
    state = await control_check(SessionLocal, ctx, agent.worker_id, force_extend=True)
    if state == "ok" and body.get("message"):
        fraction = body.get("fraction")
        await report_progress(SessionLocal, ctx,
                              None if fraction is None else float(fraction),
                              str(body["message"])[:200], worker_id=agent.worker_id)
    return {"state": state}


@router.put("/tasks/{task_id}/artifacts/{name}")
async def upload(task_id: str, name: str, request: Request, fence: int = Query(...),
                 content_type: str = Header(alias="Content-Type"),
                 content_sha: str = Header(alias="X-Content-SHA256"),
                 agent: Agent = Depends(get_agent), db: AsyncSession = Depends(get_db)) -> dict:
    ctx = await _task_context(db, agent, task_id, fence)
    if not NAME_RE.match(name):
        raise unprocessable("invalid_name", name)
    kind = (ctx.inputs.get("job") or {}).get("kind")
    media_type = content_type.split(";")[0].strip().lower()
    if media_type not in UPLOAD_TYPES.get(kind, set()):
        raise unprocessable("media_type_not_allowed", f"{media_type} for a {kind} job")
    limit = get_wf_settings().max_blob_bytes
    declared = int(request.headers.get("content-length") or 0)
    if declared > limit:
        raise WFError(413, "upload_too_large", f"{declared} > {limit} bytes")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > limit:
            raise WFError(413, "upload_too_large", f"> {limit} bytes")
    stored = await jobs.store_upload(db, bytes(data), media_type, content_sha.lower())
    # Record the upload against the lease (fenced, row-locked).
    task = (await db.execute(select(Task).where(Task.id == task_id).with_for_update()
                             .execution_options(populate_existing=True))).scalar_one()
    if task.fence != fence or task.lease_owner != agent.worker_id:
        raise conflict("stale_lease", "task lease is no longer held by this agent")
    checkpoint = dict(task.checkpoint or {})
    artifacts = dict(checkpoint.get("artifacts") or {})
    artifacts[name] = {**stored, "name": name}
    checkpoint["artifacts"] = artifacts
    task.checkpoint = checkpoint
    await db.commit()
    return stored


@router.post("/tasks/{task_id}/complete")
async def complete(task_id: str, body: dict[str, Any] = Body(...),
                   agent: Agent = Depends(get_agent),
                   db: AsyncSession = Depends(get_db)) -> dict:
    ctx = await _task_context(db, agent, task_id, int(body.get("fence", -1)))
    job = ctx.inputs.get("job") or {}
    uploaded = (ctx.checkpoint or {}).get("artifacts") or {}
    report = body.get("report") if isinstance(body.get("report"), dict) else {}
    seconds = float(body.get("seconds") or 0)
    await db.rollback()
    try:
        if job.get("kind") == "blender":
            outcome = await jobs.finalize_blender(
                SessionLocal, ctx, report, uploaded, seconds=round(seconds, 2),
                versions=_versions(body.get("versions")), worker=agent.worker_id)
        elif job.get("kind") == "capture":
            outcome = await qa.finalize_capture(SessionLocal, ctx, report, uploaded,
                                                seconds=round(seconds, 2),
                                                versions=_versions(body.get("versions")))
        elif job.get("kind") == "perf":
            outcome = qa.finalize_perf(ctx, report, seconds=round(seconds, 2),
                                       versions=_versions(body.get("versions")))
        else:
            raise unprocessable("not_a_worker_job", ctx.handler)
    except WFError as exc:
        await fail_task(SessionLocal, ctx, f"{exc.code}: {exc.message}", retryable=False,
                        worker_id=agent.worker_id)
        return {"status": "failed", "error": exc.code}
    await complete_task(SessionLocal, ctx, outcome, worker_id=agent.worker_id)
    return {"status": "succeeded"}


@router.post("/tasks/{task_id}/fail")
async def fail(task_id: str, body: dict[str, Any] = Body(...), agent: Agent = Depends(get_agent),
               db: AsyncSession = Depends(get_db)) -> dict:
    ctx = await _task_context(db, agent, task_id, int(body.get("fence", -1)))
    await db.rollback()
    error = str(body.get("error") or "agent error")[:2000]
    await fail_task(SessionLocal, ctx, f"agent: {error}", retryable=bool(body.get("retryable")),
                    worker_id=agent.worker_id)
    return {"status": "recorded"}


# ------------------------------------------------- capture data (browser job)

async def _capture_revision(db: AsyncSession, ctx: TaskContext) -> tuple[dict, set[str]]:
    branch = await db.get(Branch, ctx.branch_id)
    revision = await journal.load_revision(db, ctx.tenant_id, branch.work_head)
    scene = journal.scene_from_manifest(
        revision.manifest, world_id=ctx.world_id, branch_id=ctx.branch_id,
        revision_id=revision.id, stable_revision_id=branch.stable_head, watermark=0)
    allowed = {a["sha256"] for a in scene["assets"].values()}
    allowed.update((ctx.inputs.get("job") or {}).get("extra_blobs") or [])
    return scene, allowed


@router.get("/tasks/{task_id}/snapshot")
async def capture_snapshot(task_id: str, fence: int = Query(...),
                           agent: Agent = Depends(get_agent),
                           db: AsyncSession = Depends(get_db)) -> JSONResponse:
    ctx = await _task_context(db, agent, task_id, fence)
    if (ctx.inputs.get("job") or {}).get("kind") not in ("capture", "perf"):
        raise WFError(403, "forbidden", "snapshot only for browser jobs")
    scene, _ = await _capture_revision(db, ctx)
    return JSONResponse({"snapshot": scene, "job": ctx.inputs["job"]},
                        headers={"Cache-Control": "no-store"})


@router.get("/tasks/{task_id}/blobs/{sha256}")
async def capture_blob(task_id: str, sha256: str, fence: int = Query(...),
                       agent: Agent = Depends(get_agent),
                       db: AsyncSession = Depends(get_db)) -> Response:
    ctx = await _task_context(db, agent, task_id, fence)
    if (ctx.inputs.get("job") or {}).get("kind") not in ("capture", "perf"):
        raise WFError(403, "forbidden", "blobs only for browser jobs")
    _, allowed = await _capture_revision(db, ctx)
    if sha256 not in allowed:
        raise not_found("blob")
    blob = await db.get(Blob, sha256)
    if blob is None:
        raise not_found("blob")
    data = await read_blob_bytes(db, blob)
    return Response(content=data, media_type=blob.media_type,
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

