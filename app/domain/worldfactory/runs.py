"""Runs, tasks, leases and the supervisor loop.

Queue on PostgreSQL (SELECT ... FOR UPDATE SKIP LOCKED + lease + monotonic
fencing token), no broker (ADR-0002). The chassis worker container calls
`serve()` from app/domain/worker_cycle.py. Rules:
- no DB lock is held while a task executes;
- a result is accepted only from the current lease (fence match);
- task completion, its revision and its events commit in ONE transaction;
- the browser never schedules anything: runs continue without a client.
"""

import asyncio
import logging
import os
import socket
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.worldfactory import journal
from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.errors import WFError, conflict
from app.domain.worldfactory.models import (
    TERMINAL_RUN,
    TERMINAL_TASK,
    Branch,
    Run,
    Task,
    World,
    utcnow,
)

log = logging.getLogger("worldfactory.runs")

WORKER_ID = f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
CLAIMABLE_RUN = ("queued", "running")


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


@dataclass
class TaskOutcome:
    """What a handler produced; committed atomically by `complete_task`."""

    operations: list[dict] | None = None
    reason: str | None = None
    playable: bool = False
    impact: dict | None = None
    result: dict | None = None
    # Edits commit against the revision they were computed from (CAS): a
    # concurrent change fails with stale_base instead of being overwritten.
    base_revision: str | None = None


@dataclass(frozen=True)
class TaskContext:
    task_id: str
    run_id: str
    tenant_id: str
    world_id: str
    branch_id: str
    seed: int
    handler: str
    inputs: dict
    fence: int


Handler = Callable[[async_sessionmaker[AsyncSession], TaskContext], Awaitable[TaskOutcome]]


def run_wire(run: Run, tasks: list[Task]) -> dict:
    total = sum(t.weight for t in tasks) or 1
    accepted = sum(t.weight for t in tasks if t.status == "succeeded")
    return {
        "run_id": run.id,
        "world_id": run.world_id,
        "branch_id": run.branch_id,
        "kind": run.kind,
        "status": run.status,
        "plan": run.plan,
        "budget": {"mode": run.budget_mode, "currency": run.budget_currency,
                   "maximum": run.budget_maximum},
        "progress": {"accepted_weight": accepted, "total_weight": total,
                     "ratio": round(accepted / total, 4)},
        "error": run.error,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "last_heartbeat_at": (_aware(run.last_heartbeat_at).isoformat()
                              if run.last_heartbeat_at else None),
        "tasks": [
            {"task_id": t.id, "position": t.position, "handler": t.handler, "title": t.title,
             "status": t.status, "attempts": t.attempts, "weight": t.weight, "error": t.error}
            for t in sorted(tasks, key=lambda t: t.position)
        ],
    }


async def add_run(db: AsyncSession, branch: Branch, *, kind: str,
                  plan: list[tuple[str, str, int]], budget: dict, inputs: dict) -> tuple[Run, list[Task]]:
    """Create a run with a linear task chain and emit run.started + plan (locked branch)."""
    run = Run(tenant_id=branch.tenant_id, world_id=branch.world_id, branch_id=branch.id,
              kind=kind, status="queued", budget_mode=budget["mode"],
              budget_currency=budget["currency"], budget_maximum=budget["maximum"])
    db.add(run)
    await db.flush()
    tasks: list[Task] = []
    previous: str | None = None
    for position, (handler, title, weight) in enumerate(plan, start=1):
        task = Task(tenant_id=branch.tenant_id, run_id=run.id, position=position,
                    handler=handler, title=title, weight=weight, inputs=inputs,
                    depends_on=[previous] if previous else [])
        db.add(task)
        await db.flush()
        tasks.append(task)
        previous = task.id
    run.plan = {
        "version": 1,
        "steps": [{"task_id": t.id, "handler": t.handler, "title": t.title, "weight": t.weight}
                  for t in tasks],
    }
    branch.active_mutation_run = run.id
    await journal.append_event(db, branch, "run.started",
                               {"kind": kind, "budget": run_wire(run, tasks)["budget"]},
                               run_id=run.id)
    await journal.append_event(db, branch, "run.plan_ready", {"plan": run.plan}, run_id=run.id)
    return run, tasks


# --------------------------------------------------------------------------- claim

async def claim_task(factory: async_sessionmaker[AsyncSession],
                     worker_id: str = WORKER_ID) -> TaskContext | None:
    settings = get_wf_settings()
    now = utcnow()
    async with factory() as db:
        # Candidates are read WITHOUT locks; only the row actually claimed is
        # locked (SKIP LOCKED), so concurrent workers never block or starve
        # each other on tasks that are not ready yet.
        candidates = (
            await db.execute(
                select(Task.id, Task.depends_on)
                .join(Run, Run.id == Task.run_id)
                .where(Task.status == "queued", Task.available_at <= now,
                       Run.status.in_(CLAIMABLE_RUN))
                .order_by(Task.available_at, Task.position)
                .limit(50)
            )
        ).all()
        for task_id, depends_on in candidates:
            if depends_on:
                statuses = (
                    await db.execute(select(Task.status).where(Task.id.in_(depends_on)))
                ).scalars().all()
                if len(statuses) != len(depends_on) or any(s != "succeeded" for s in statuses):
                    continue
            task = (
                await db.execute(
                    select(Task).where(Task.id == task_id, Task.status == "queued")
                    .with_for_update(skip_locked=True)
                    .execution_options(populate_existing=True)
                )
            ).scalar_one_or_none()
            if task is None:
                continue  # claimed by another worker meanwhile
            # Lock order everywhere: task -> run -> branch (no deadlock cycle).
            run = (
                await db.execute(select(Run).where(Run.id == task.run_id).with_for_update())
            ).scalar_one()
            world = await db.get(World, run.world_id)
            task.status = "running"
            task.attempts += 1
            task.fence += 1
            task.lease_owner = worker_id
            task.lease_expires_at = now + timedelta(seconds=settings.lease_seconds)
            task.started_at = now
            branch = await journal.lock_branch(db, run.branch_id, run.tenant_id)
            if run.status == "queued":
                run.status = "running"
                run.started_at = now
            run.last_heartbeat_at = now
            await journal.append_event(
                db, branch, "task.started",
                {"title": task.title, "handler": task.handler, "attempt": task.attempts},
                run_id=run.id, task_id=task.id)
            context = TaskContext(
                task_id=task.id, run_id=run.id, tenant_id=run.tenant_id,
                world_id=run.world_id, branch_id=run.branch_id, seed=world.seed,
                handler=task.handler, inputs=dict(task.inputs or {}), fence=task.fence)
            await db.commit()
            return context
        await db.rollback()
    return None


async def extend_lease(factory: async_sessionmaker[AsyncSession], ctx: TaskContext,
                       worker_id: str = WORKER_ID) -> bool:
    settings = get_wf_settings()
    async with factory() as db:
        task = (
            await db.execute(select(Task).where(Task.id == ctx.task_id).with_for_update())
        ).scalar_one_or_none()
        if task is None or task.fence != ctx.fence or task.lease_owner != worker_id:
            await db.rollback()
            return False
        task.lease_expires_at = utcnow() + timedelta(seconds=settings.lease_seconds)
        await db.commit()
        return True


async def _locked_current_task(db: AsyncSession, ctx: TaskContext, worker_id: str) -> Task:
    task = (
        await db.execute(select(Task).where(Task.id == ctx.task_id).with_for_update())
    ).scalar_one_or_none()
    if (task is None or task.status != "running" or task.fence != ctx.fence
            or task.lease_owner != worker_id):
        raise conflict("stale_lease", "task lease is no longer held by this worker")
    return task


async def complete_task(factory: async_sessionmaker[AsyncSession], ctx: TaskContext,
                        outcome: TaskOutcome, worker_id: str = WORKER_ID) -> None:
    """Fence check + revision + task.completed in one transaction."""
    async with factory() as db:
        task = await _locked_current_task(db, ctx, worker_id)
        run = (
            await db.execute(select(Run).where(Run.id == ctx.run_id).with_for_update())
        ).scalar_one()
        branch = await journal.lock_branch(db, ctx.branch_id, ctx.tenant_id)
        task.status = "validating"
        revision_id = None
        if outcome.operations:
            revision, _ = await journal.commit_revision(
                db, branch, base_revision=outcome.base_revision or branch.work_head,
                operations=outcome.operations,
                reason=outcome.reason or task.title, playable=outcome.playable,
                run_id=ctx.run_id, task_id=ctx.task_id, impact=outcome.impact)
            revision_id = revision.id
        task.status = "succeeded"
        task.finished_at = utcnow()
        task.lease_owner = None
        task.lease_expires_at = None
        task.result = {**(outcome.result or {}), "revision_id": revision_id}
        run.last_heartbeat_at = utcnow()
        await journal.append_event(
            db, branch, "task.completed",
            {"title": task.title, "revision_id": revision_id, "result": outcome.result or {}},
            run_id=ctx.run_id, task_id=ctx.task_id)
        await db.commit()


async def fail_task(factory: async_sessionmaker[AsyncSession], ctx: TaskContext, error: str,
                    *, retryable: bool, worker_id: str = WORKER_ID) -> None:
    async with factory() as db:
        try:
            task = await _locked_current_task(db, ctx, worker_id)
        except WFError:
            await db.rollback()
            return
        branch = await journal.lock_branch(db, ctx.branch_id, ctx.tenant_id)
        task.lease_owner = None
        task.lease_expires_at = None
        task.error = error[:2000]
        if retryable and task.attempts < task.max_attempts:
            task.status = "queued"
            task.available_at = utcnow() + timedelta(seconds=2 ** task.attempts)
        else:
            task.status = "failed"
            task.finished_at = utcnow()
        await journal.append_event(
            db, branch, "task.failed",
            {"title": task.title, "error": error[:500], "will_retry": task.status == "queued",
             "attempt": task.attempts},
            run_id=ctx.run_id, task_id=ctx.task_id)
        await db.commit()


# --------------------------------------------------------------------- commands

async def command_run(db: AsyncSession, run: Run, command: str) -> Run:
    """pause | resume | cancel. Caller holds the tenant check. Idempotent."""
    run = (
        await db.execute(select(Run).where(Run.id == run.id).with_for_update()
                         .execution_options(populate_existing=True))
    ).scalar_one()
    branch = await journal.lock_branch(db, run.branch_id, run.tenant_id)
    running = (
        await db.execute(select(func.count()).select_from(Task)
                         .where(Task.run_id == run.id, Task.status.in_(("running", "validating"))))
    ).scalar_one()
    if run.status in TERMINAL_RUN:
        if command == "cancel" and run.status == "cancelled":
            return run
        raise conflict("run_terminal", f"run is {run.status}; start a new run to continue")
    if command == "pause":
        if run.status in ("paused", "pausing"):
            return run
        run.status = "pausing" if running else "paused"
        if run.status == "paused":
            await journal.append_event(db, branch, "run.paused", {"reason": "user"},
                                       run_id=run.id)
    elif command == "resume":
        if run.status not in ("paused", "pausing"):
            return run
        run.status = "running" if run.started_at else "queued"
        await journal.append_event(db, branch, "run.summary",
                                   {"status": run.status, "message": "Reprise demandée"},
                                   run_id=run.id)
    elif command == "cancel":
        if run.status == "cancelling":
            return run
        run.status = "cancelling" if running else "cancelled"
        if run.status == "cancelled":
            await _finish_cancel(db, branch, run)
    else:
        raise WFError(422, "unknown_command", command)
    return run


async def _finish_cancel(db: AsyncSession, branch: Branch, run: Run) -> None:
    queued = (
        await db.execute(select(Task).where(Task.run_id == run.id, Task.status == "queued"))
    ).scalars().all()
    for task in queued:
        task.status = "cancelled"
        task.finished_at = utcnow()
    run.status = "cancelled"
    run.finished_at = utcnow()
    if branch.active_mutation_run == run.id:
        branch.active_mutation_run = None
    await journal.append_event(db, branch, "run.cancelled",
                               {"cancelled_tasks": len(queued)}, run_id=run.id)


# ------------------------------------------------------------------- supervisor

async def supervise(factory: async_sessionmaker[AsyncSession]) -> None:
    """Recover expired leases, settle cooperative states, heartbeat, finish runs."""
    settings = get_wf_settings()
    now = utcnow()
    async with factory() as db:
        expired = (
            await db.execute(
                select(Task).where(Task.status.in_(("running", "validating")),
                                   Task.lease_expires_at < now)
                .with_for_update(skip_locked=True)
            )
        ).scalars().all()
        for task in expired:
            run = await db.get(Run, task.run_id)
            branch = await journal.lock_branch(db, run.branch_id, run.tenant_id)
            task.lease_owner = None
            task.lease_expires_at = None
            if task.attempts < task.max_attempts:
                task.status = "queued"
                task.available_at = now
            else:
                task.status = "failed"
                task.finished_at = now
                task.error = "lease expired too many times"
            await journal.append_event(
                db, branch, "task.failed",
                {"title": task.title, "error": "worker lease expired",
                 "will_retry": task.status == "queued", "attempt": task.attempts},
                run_id=run.id, task_id=task.id)
        await db.commit()

    async with factory() as db:
        active = (
            await db.execute(
                select(Run).where(Run.status.in_(("queued", "running", "pausing", "cancelling")))
                .with_for_update(skip_locked=True)
            )
        ).scalars().all()
        for run in active:
            tasks = (await db.execute(select(Task).where(Task.run_id == run.id))).scalars().all()
            in_flight = any(t.status in ("running", "validating") for t in tasks)
            branch = await journal.lock_branch(db, run.branch_id, run.tenant_id)
            if run.status == "pausing" and not in_flight:
                run.status = "paused"
                await journal.append_event(db, branch, "run.paused", {"reason": "user"},
                                           run_id=run.id)
                continue
            if run.status == "cancelling" and not in_flight:
                await _finish_cancel(db, branch, run)
                continue
            if tasks and all(t.status in TERMINAL_TASK for t in tasks):
                failed = [t for t in tasks if t.status == "failed"]
                run.status = "failed" if failed else "succeeded"
                run.error = failed[0].error if failed else None
                run.finished_at = now
                if branch.active_mutation_run == run.id:
                    branch.active_mutation_run = None
                accepted = sum(t.weight for t in tasks if t.status == "succeeded")
                await journal.append_event(
                    db, branch, "run.completed",
                    {"status": run.status, "work_head": branch.work_head,
                     "stable_head": branch.stable_head,
                     "accepted_weight": accepted, "total_weight": sum(t.weight for t in tasks),
                     "external_cost": {"currency": run.budget_currency, "computed": "0",
                                       "reserved": "0", "unknown": False}},
                    run_id=run.id)
                continue
            last = _aware(run.last_heartbeat_at) or _aware(run.created_at) or now
            if run.status == "running" and (now - last).total_seconds() >= settings.heartbeat_seconds:
                run.last_heartbeat_at = now
                done = sum(1 for t in tasks if t.status == "succeeded")
                await journal.append_event(
                    db, branch, "run.heartbeat",
                    {"tasks_done": done, "tasks_total": len(tasks), "in_flight": in_flight},
                    run_id=run.id)
        await db.commit()


# ------------------------------------------------------------------------ serve

async def execute_one(factory: async_sessionmaker[AsyncSession],
                      handlers: dict[str, Handler]) -> bool:
    """Claim and execute one task. Returns True if a task was processed."""
    ctx = await claim_task(factory)
    if ctx is None:
        return False
    settings = get_wf_settings()
    handler = handlers.get(ctx.handler)
    if handler is None:
        await fail_task(factory, ctx, f"no handler for {ctx.handler}", retryable=False)
        return True

    async def keep_lease() -> None:
        while True:
            await asyncio.sleep(max(5, settings.lease_seconds // 3))
            if not await extend_lease(factory, ctx):
                return

    keeper = asyncio.create_task(keep_lease())
    try:
        outcome = await handler(factory, ctx)
    except WFError as exc:
        keeper.cancel()
        await fail_task(factory, ctx, f"{exc.code}: {exc.message}", retryable=False)
        return True
    except Exception as exc:  # noqa: BLE001 — a broken handler must not kill the loop
        keeper.cancel()
        log.exception("task %s failed", ctx.task_id)
        await fail_task(factory, ctx, f"{type(exc).__name__}: {exc}", retryable=True)
        return True
    keeper.cancel()
    try:
        await complete_task(factory, ctx, outcome)
    except WFError as exc:
        if exc.code == "stale_lease":
            log.warning("dropped stale result for task %s", ctx.task_id)
        else:
            await fail_task(factory, ctx, f"{exc.code}: {exc.message}", retryable=False)
    return True


async def serve(factory: async_sessionmaker[AsyncSession], handlers: dict[str, Handler],
                stop: asyncio.Event) -> None:
    settings = get_wf_settings()
    log.info("World Factory worker %s started", WORKER_ID)
    while not stop.is_set():
        try:
            await supervise(factory)
            worked = await execute_one(factory, handlers)
        except Exception:  # noqa: BLE001
            log.exception("worker loop error")
            worked = False
        if not worked:
            try:
                await asyncio.wait_for(stop.wait(), timeout=settings.worker_poll_seconds)
            except asyncio.TimeoutError:
                pass
