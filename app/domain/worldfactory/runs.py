"""Runs, task DAG, leases, the worker executor and the supervisor.

Queue on PostgreSQL (SELECT ... FOR UPDATE SKIP LOCKED + lease + monotonic
fencing token), no broker (ADR-0002). The chassis worker container calls
`serve()` from app/domain/worker_cycle.py. Rules:
- a run is a DAG of tasks (explicit `depends_on`); a task is claimable when
  all its dependencies succeeded; a failed task skips its dependents;
- no DB lock is held while a task executes; the executor polls for cancel and
  renews its lease beside the handler, and enforces the task timeout;
- a result is accepted only from the current lease (fence match);
- task completion, its revision and its events commit in ONE transaction;
- the supervisor runs in its own loop, independent of task execution: it
  emits heartbeats (30 s) and template summaries (<= 120 s) even while a
  worker is silent, recovers expired leases and finishes runs;
- a blocked task (budget, unknown usage, provider timeout) puts the run in
  `blocked`: it waits for a decision (resume after reconciliation, or cancel);
- the browser never schedules anything: runs continue without a client.
"""

import asyncio
import contextlib
import logging
import os
import socket
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.worldfactory import journal
from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.errors import WFError, conflict, unprocessable
from app.domain.worldfactory.models import (
    TERMINAL_RUN,
    TERMINAL_TASK,
    Branch,
    Run,
    Task,
    Worker,
    World,
    utcnow,
)

log = logging.getLogger("worldfactory.runs")

WORKER_ID = f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
CLAIMABLE_RUN = ("queued", "running")
ACTIVE_RUN = ("queued", "planning", "running", "pausing", "cancelling", "paused", "blocked")
IN_FLIGHT = ("running", "validating")


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


class TaskBlocked(Exception):
    """Raised by a handler (or the gateway) when a decision is required."""

    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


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
    # Gate passed on `base_revision` (no operations): move stable_head to it.
    # Refused (stale_base) if the work head moved since the gate read it.
    promote: bool = False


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
    key: str | None = None
    attempt: int = 1
    timeout_seconds: int = 300
    worker_id: str = WORKER_ID
    checkpoint: dict | None = field(default=None, hash=False, compare=False)


Handler = Callable[[async_sessionmaker[AsyncSession], TaskContext], Awaitable[TaskOutcome]]


# ------------------------------------------------------------------- liveness

def liveness(task: Task, now: datetime) -> dict | None:
    """active | silent | lost for an in-flight task (None otherwise)."""
    if task.status not in IN_FLIGHT:
        return None
    settings = get_wf_settings()
    last_signal = _aware(task.last_progress_at) or _aware(task.started_at) or now
    silent_for = max(0.0, (now - last_signal).total_seconds())
    lease = _aware(task.lease_expires_at)
    if lease is None or lease < now:
        state = "lost"
    elif silent_for >= settings.silence_seconds:
        state = "silent"
    else:
        state = "active"
    started = _aware(task.started_at) or now
    return {"state": state, "silent_for_s": round(silent_for, 1),
            "elapsed_s": round((now - started).total_seconds(), 1),
            "worker": task.lease_owner, "timeout_s": task.timeout_seconds}


def progress_figures(tasks: list[Task]) -> dict:
    total = sum(t.weight for t in tasks) or 1
    accepted = sum(t.weight for t in tasks if t.status == "succeeded")
    return {"accepted_weight": accepted, "total_weight": total,
            "ratio": round(accepted / total, 4),
            "tasks_done": sum(1 for t in tasks if t.status == "succeeded"),
            "tasks_total": len(tasks)}


def run_wire(run: Run, tasks: list[Task]) -> dict:
    now = utcnow()
    by_id = {t.id: t for t in tasks}
    return {
        "run_id": run.id,
        "world_id": run.world_id,
        "branch_id": run.branch_id,
        "kind": run.kind,
        "status": run.status,
        "blocked_reason": run.blocked_reason,
        "plan": run.plan,
        "budget": {"mode": run.budget_mode, "currency": run.budget_currency,
                   "maximum": run.budget_maximum},
        "progress": progress_figures(tasks),
        "error": run.error,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "started_at": _aware(run.started_at).isoformat() if run.started_at else None,
        "finished_at": _aware(run.finished_at).isoformat() if run.finished_at else None,
        "last_heartbeat_at": (_aware(run.last_heartbeat_at).isoformat()
                              if run.last_heartbeat_at else None),
        "last_summary_at": (_aware(run.last_summary_at).isoformat()
                            if run.last_summary_at else None),
        "tasks": [
            {"task_id": t.id, "key": t.key, "position": t.position, "handler": t.handler,
             "title": t.title, "status": t.status, "attempts": t.attempts,
             "max_attempts": t.max_attempts, "weight": t.weight, "error": t.error,
             "capability": t.capability, "timeout_seconds": t.timeout_seconds,
             "depends_on": [by_id[d].key or d if d in by_id else d for d in (t.depends_on or [])],
             "progress": t.progress, "has_checkpoint": t.checkpoint is not None,
             "liveness": liveness(t, now)}
            for t in sorted(tasks, key=lambda t: t.position)
        ],
    }


# ------------------------------------------------------------------------ plan

PlanInput = list[tuple[str, str, int]] | list[dict]


def normalize_plan(plan: PlanInput) -> list[dict]:
    """Validate a plan into DAG steps in topological order.

    Legacy form: [(handler, title, weight)] = a linear chain.
    DAG form: [{"key", "handler", "title", "weight", "depends_on": [keys],
                "capability"?, "timeout_seconds"?, "inputs"?}].
    """
    settings = get_wf_settings()
    steps: list[dict] = []
    if plan and isinstance(plan[0], tuple):
        previous = None
        for handler, title, weight in plan:  # type: ignore[misc]
            key = handler.split(".")[-1]
            steps.append({"key": key, "handler": handler, "title": title, "weight": weight,
                          "depends_on": [previous] if previous else []})
            previous = key
    else:
        steps = [dict(s) for s in plan]  # type: ignore[arg-type]
    keys = [s["key"] for s in steps]
    if len(set(keys)) != len(keys):
        raise unprocessable("invalid_plan", "duplicate step keys")
    for step in steps:
        step.setdefault("depends_on", [])
        step.setdefault("weight", 1)
        step.setdefault("capability", "cpu")
        step.setdefault("timeout_seconds", settings.default_task_timeout_seconds)
        missing = [d for d in step["depends_on"] if d not in keys]
        if missing:
            raise unprocessable("invalid_plan", f"unknown dependencies {missing}")
        if step["weight"] < 0 or step["timeout_seconds"] <= 0:
            raise unprocessable("invalid_plan", "invalid weight or timeout")
    ordered: list[dict] = []
    placed: set[str] = set()
    remaining = list(steps)
    while remaining:
        ready = [s for s in remaining if all(d in placed for d in s["depends_on"])]
        if not ready:
            raise unprocessable("invalid_plan", "dependency cycle",
                                {"steps": [s["key"] for s in remaining]})
        for step in ready:
            ordered.append(step)
            placed.add(step["key"])
            remaining.remove(step)
    return ordered


async def add_run(db: AsyncSession, branch: Branch, *, kind: str, plan: PlanInput,
                  budget: dict, inputs: dict) -> tuple[Run, list[Task]]:
    """Create a run with its task DAG and emit run.started + plan (locked branch)."""
    steps = normalize_plan(plan)
    from app.domain.worldfactory.planner import skills  # late: skills -> handlers -> runs

    skills.check_plan(steps)  # D033: approved, enabled skills only
    run = Run(tenant_id=branch.tenant_id, world_id=branch.world_id, branch_id=branch.id,
              kind=kind, status="queued", budget_mode=budget["mode"],
              budget_currency=budget["currency"], budget_maximum=str(budget["maximum"]))
    db.add(run)
    await db.flush()
    tasks: list[Task] = []
    ids: dict[str, str] = {}
    for position, step in enumerate(steps, start=1):
        task = Task(tenant_id=branch.tenant_id, run_id=run.id, position=position,
                    key=step["key"], handler=step["handler"], title=step["title"],
                    weight=step["weight"], inputs={**inputs, **step.get("inputs", {})},
                    depends_on=[ids[d] for d in step["depends_on"]],
                    capability=step["capability"], timeout_seconds=step["timeout_seconds"])
        db.add(task)
        await db.flush()
        ids[step["key"]] = task.id
        tasks.append(task)
    run.plan = {
        "version": 1,
        "steps": [{"task_id": t.id, "key": t.key, "handler": t.handler, "title": t.title,
                   "weight": t.weight, "capability": t.capability,
                   "depends_on": [s for s in step["depends_on"]]}
                  for t, step in zip(tasks, steps)],
    }
    branch.active_mutation_run = run.id
    await journal.append_event(db, branch, "run.started",
                               {"kind": kind, "budget": run_wire(run, tasks)["budget"]},
                               run_id=run.id)
    await journal.append_event(db, branch, "run.plan_ready", {"plan": run.plan}, run_id=run.id)
    return run, tasks


# ----------------------------------------------------------------------- claim

def worker_capabilities() -> list[str]:
    return [c.strip() for c in get_wf_settings().worker_capabilities.split(",") if c.strip()]


async def claim_task(factory: async_sessionmaker[AsyncSession], worker_id: str = WORKER_ID,
                     capabilities: list[str] | None = None,
                     tenant_id: str | None = None) -> TaskContext | None:
    """Claim the next ready task. `tenant_id`: a remote agent only ever sees
    the tasks of the tenant its token belongs to."""
    settings = get_wf_settings()
    capabilities = capabilities or worker_capabilities()
    now = utcnow()
    scope = [Run.tenant_id == tenant_id] if tenant_id is not None else []
    async with factory() as db:
        # Candidates are read WITHOUT locks; only the row actually claimed is
        # locked (SKIP LOCKED), so concurrent workers never block or starve
        # each other on tasks that are not ready yet.
        candidates = (
            await db.execute(
                select(Task.id, Task.depends_on)
                .join(Run, Run.id == Task.run_id)
                .where(Task.status == "queued", Task.available_at <= now,
                       Task.capability.in_(capabilities), Run.status.in_(CLAIMABLE_RUN),
                       *scope)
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
                await db.execute(select(Run).where(Run.id == task.run_id).with_for_update()
                                 .execution_options(populate_existing=True))
            ).scalar_one()
            if run.status not in CLAIMABLE_RUN:
                continue
            world = await db.get(World, run.world_id)
            task.status = "running"
            task.attempts += 1
            task.fence += 1
            task.lease_owner = worker_id
            task.lease_expires_at = now + timedelta(seconds=settings.lease_seconds)
            task.started_at = now
            task.last_progress_at = now
            task.progress = None
            branch = await journal.lock_branch(db, run.branch_id, run.tenant_id)
            if run.status == "queued":
                run.status = "running"
                run.started_at = now
            await journal.append_event(
                db, branch, "task.started",
                {"title": task.title, "handler": task.handler, "attempt": task.attempts,
                 "worker": worker_id, "resumed_from_checkpoint": task.checkpoint is not None},
                run_id=run.id, task_id=task.id)
            context = TaskContext(
                task_id=task.id, run_id=run.id, tenant_id=run.tenant_id,
                world_id=run.world_id, branch_id=run.branch_id, seed=world.seed,
                handler=task.handler, inputs=dict(task.inputs or {}), fence=task.fence,
                key=task.key, attempt=task.attempts, timeout_seconds=task.timeout_seconds,
                worker_id=worker_id,
                checkpoint=dict(task.checkpoint) if task.checkpoint is not None else None)
            await db.commit()
            return context
        await db.rollback()
    return None


async def _locked_current_task(db: AsyncSession, ctx: TaskContext, worker_id: str) -> Task:
    task = (
        await db.execute(select(Task).where(Task.id == ctx.task_id).with_for_update()
                         .execution_options(populate_existing=True))
    ).scalar_one_or_none()
    if (task is None or task.status != "running" or task.fence != ctx.fence
            or task.lease_owner != worker_id):
        raise conflict("stale_lease", "task lease is no longer held by this worker")
    return task


async def extend_lease(factory: async_sessionmaker[AsyncSession], ctx: TaskContext,
                       worker_id: str = WORKER_ID) -> bool:
    return await control_check(factory, ctx, worker_id, force_extend=True) != "lost"


async def control_check(factory: async_sessionmaker[AsyncSession], ctx: TaskContext,
                        worker_id: str = WORKER_ID, *, force_extend: bool = False) -> str:
    """ok | cancel | lost. Renews the lease when a third of it has elapsed."""
    settings = get_wf_settings()
    async with factory() as db:
        try:
            task = await _locked_current_task(db, ctx, worker_id)
        except WFError:
            await db.rollback()
            return "lost"
        run_status = (await db.execute(select(Run.status).where(Run.id == ctx.run_id))).scalar_one()
        now = utcnow()
        lease = _aware(task.lease_expires_at) or now
        if force_extend or (lease - now).total_seconds() < settings.lease_seconds * 2 / 3:
            task.lease_expires_at = now + timedelta(seconds=settings.lease_seconds)
        await db.commit()
        return "cancel" if run_status in ("cancelling", "cancelled") else "ok"


async def report_progress(factory: async_sessionmaker[AsyncSession], ctx: TaskContext,
                          fraction: float | None, message: str, *,
                          worker_id: str | None = None) -> None:
    """Record real progress of the handler (coalesced task.progress events)."""
    settings = get_wf_settings()
    worker_id = worker_id or ctx.worker_id
    async with factory() as db:
        try:
            task = await _locked_current_task(db, ctx, worker_id)
        except WFError:
            await db.rollback()
            return
        now = utcnow()
        previous = task.progress or {}
        last_event = previous.get("event_at")
        due = (last_event is None or (now - datetime.fromisoformat(last_event)).total_seconds()
               >= settings.progress_event_min_seconds)
        value = None if fraction is None else round(max(0.0, min(1.0, fraction)), 4)
        task.progress = {"fraction": value, "message": message[:200],
                         "event_at": now.isoformat() if due else last_event}
        task.last_progress_at = now
        if due:
            branch = await journal.lock_branch(db, ctx.branch_id, ctx.tenant_id)
            await journal.append_event(db, branch, "task.progress",
                                       {"title": task.title, "fraction": value,
                                        "message": message[:200]},
                                       run_id=ctx.run_id, task_id=ctx.task_id)
        await db.commit()


async def save_checkpoint(factory: async_sessionmaker[AsyncSession], ctx: TaskContext,
                          data: dict, *, label: str = "", worker_id: str | None = None) -> bool:
    """Persist a resume point for this task (fenced). Returns False if the lease is lost."""
    worker_id = worker_id or ctx.worker_id
    async with factory() as db:
        try:
            task = await _locked_current_task(db, ctx, worker_id)
        except WFError:
            await db.rollback()
            return False
        task.checkpoint = data
        task.last_progress_at = utcnow()
        branch = await journal.lock_branch(db, ctx.branch_id, ctx.tenant_id)
        await journal.append_event(db, branch, "checkpoint.saved",
                                   {"title": task.title, "label": label[:200],
                                    "attempt": task.attempts},
                                   run_id=ctx.run_id, task_id=ctx.task_id)
        await db.commit()
        return True


# ------------------------------------------------------------------ outcomes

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
        task.progress = {"fraction": 1.0, "message": "terminé"}
        task.result = {**(outcome.result or {}), "revision_id": revision_id}
        await journal.append_event(
            db, branch, "task.completed",
            {"title": task.title, "revision_id": revision_id, "result": outcome.result or {}},
            run_id=ctx.run_id, task_id=ctx.task_id)
        if outcome.promote:
            target = revision_id or outcome.base_revision
            if target is None:
                raise unprocessable("invalid_outcome", "promotion needs a validated revision")
            await journal.promote_stable(db, branch, target, run_id=ctx.run_id,
                                         task_id=ctx.task_id)
            task.result = {**task.result, "stable_revision_id": target}
        await db.commit()


async def _skip_dependents(db: AsyncSession, branch: Branch, run_id: str, failed: Task) -> int:
    """A failed task makes every transitive dependent unreachable: mark them skipped."""
    tasks = (await db.execute(select(Task).where(Task.run_id == run_id))).scalars().all()
    blocked_ids = {failed.id}
    skipped = 0
    changed = True
    while changed:
        changed = False
        for task in tasks:
            if task.status == "queued" and blocked_ids & set(task.depends_on or []):
                task.status = "skipped"
                task.finished_at = utcnow()
                task.error = f"dependency failed: {failed.title}"
                blocked_ids.add(task.id)
                skipped += 1
                changed = True
                await journal.append_event(
                    db, branch, "task.cancelled",
                    {"title": task.title, "reason": "dependency_failed",
                     "failed_task": failed.id},
                    run_id=run_id, task_id=task.id)
    return skipped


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
             "attempt": task.attempts, "has_checkpoint": task.checkpoint is not None},
            run_id=ctx.run_id, task_id=ctx.task_id)
        if task.status == "failed":
            await _skip_dependents(db, branch, ctx.run_id, task)
        await db.commit()


async def block_task(factory: async_sessionmaker[AsyncSession], ctx: TaskContext,
                     blocked: TaskBlocked, worker_id: str = WORKER_ID) -> None:
    """The task needs a decision: the run waits in `blocked` (no automatic retry)."""
    async with factory() as db:
        try:
            task = await _locked_current_task(db, ctx, worker_id)
        except WFError:
            await db.rollback()
            return
        run = (
            await db.execute(select(Run).where(Run.id == ctx.run_id).with_for_update())
        ).scalar_one()
        branch = await journal.lock_branch(db, ctx.branch_id, ctx.tenant_id)
        task.status = "blocked"
        task.lease_owner = None
        task.lease_expires_at = None
        task.finished_at = utcnow()
        task.error = f"{blocked.code}: {blocked.message}"[:2000]
        payload = {"title": task.title, "code": blocked.code, "message": blocked.message,
                   "details": blocked.details}
        await journal.append_event(db, branch, "task.blocked", payload,
                                   run_id=ctx.run_id, task_id=ctx.task_id)
        if run.status not in ("cancelling", "cancelled"):
            run.status = "blocked"
            run.blocked_reason = f"{blocked.code}: {blocked.message}"[:2000]
            await journal.append_event(db, branch, "run.blocked", payload, run_id=ctx.run_id)
        await db.commit()


async def cancel_inflight(factory: async_sessionmaker[AsyncSession], ctx: TaskContext,
                          reason: str, worker_id: str = WORKER_ID) -> None:
    async with factory() as db:
        try:
            task = await _locked_current_task(db, ctx, worker_id)
        except WFError:
            await db.rollback()
            return
        branch = await journal.lock_branch(db, ctx.branch_id, ctx.tenant_id)
        task.status = "cancelled"
        task.lease_owner = None
        task.lease_expires_at = None
        task.finished_at = utcnow()
        await journal.append_event(db, branch, "task.cancelled",
                                   {"title": task.title, "reason": reason,
                                    "kept_checkpoint": task.checkpoint is not None},
                                   run_id=ctx.run_id, task_id=ctx.task_id)
        await db.commit()


# -------------------------------------------------------------------- commands

async def command_run(db: AsyncSession, run: Run, command: str) -> Run:
    """pause | resume | cancel. Caller holds the tenant check. Idempotent."""
    run = (
        await db.execute(select(Run).where(Run.id == run.id).with_for_update()
                         .execution_options(populate_existing=True))
    ).scalar_one()
    branch = await journal.lock_branch(db, run.branch_id, run.tenant_id)
    running = (
        await db.execute(select(func.count()).select_from(Task)
                         .where(Task.run_id == run.id, Task.status.in_(IN_FLIGHT)))
    ).scalar_one()
    if run.status in TERMINAL_RUN:
        if command == "cancel" and run.status == "cancelled":
            return run
        raise conflict("run_terminal", f"run is {run.status}; start a new run to continue")
    if command == "pause":
        if run.status in ("paused", "pausing", "blocked"):
            return run
        run.status = "pausing" if running else "paused"
        if run.status == "paused":
            await journal.append_event(db, branch, "run.paused", {"reason": "user"},
                                       run_id=run.id)
    elif command == "resume":
        if run.status == "blocked":
            blocked = (
                await db.execute(select(Task).where(Task.run_id == run.id,
                                                    Task.status == "blocked"))
            ).scalars().all()
            for task in blocked:
                task.status = "queued"
                task.available_at = utcnow()
                task.finished_at = None
            run.status = "running" if run.started_at else "queued"
            reason = run.blocked_reason
            run.blocked_reason = None
            await journal.append_event(
                db, branch, "run.summary",
                {"status": run.status, "message": f"Reprise après blocage ({reason})",
                 "requeued_tasks": len(blocked)}, run_id=run.id)
            return run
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
    pending = (
        await db.execute(select(Task).where(Task.run_id == run.id,
                                            Task.status.in_(("queued", "blocked"))))
    ).scalars().all()
    for task in pending:
        task.status = "cancelled"
        task.finished_at = utcnow()
    run.status = "cancelled"
    run.finished_at = utcnow()
    run.blocked_reason = None
    if branch.active_mutation_run == run.id:
        branch.active_mutation_run = None
    from app.domain.worldfactory import ledger  # local import: ledger imports models only

    await journal.append_event(db, branch, "run.cancelled",
                               {"cancelled_tasks": len(pending),
                                "external_cost": await ledger.run_cost_brief(db, run)},
                               run_id=run.id)


# ------------------------------------------------------------------ supervisor

RUN_LABEL = {"queued": "En file", "running": "En cours", "pausing": "Pause demandée",
             "cancelling": "Annulation", "blocked": "Bloqué", "paused": "En pause"}
STATE_LABEL = {"active": "actif", "silent": "silencieux", "lost": "worker perdu"}


def summary_payload(run: Run, tasks: list[Task], costs: dict, now: datetime) -> dict:
    """Human summary built from metrics and templates (never by a model)."""
    figures = progress_figures(tasks)
    running = []
    for task in sorted(tasks, key=lambda t: t.position):
        state = liveness(task, now)
        if state:
            fraction = (task.progress or {}).get("fraction")
            running.append({"task_id": task.id, "title": task.title, **state,
                            "fraction": fraction})
    upcoming = [t.title for t in sorted(tasks, key=lambda t: t.position) if t.status == "queued"]
    retries = sum(max(0, t.attempts - 1) for t in tasks)
    failed = [t.title for t in tasks if t.status == "failed"]
    parts = [f"[{now.strftime('%H:%M')} UTC] {RUN_LABEL.get(run.status, run.status)}",
             f"{figures['tasks_done']}/{figures['tasks_total']} tâches validées "
             f"({round(figures['ratio'] * 100)} % pondéré)"]
    for item in running:
        detail = STATE_LABEL[item["state"]]
        if item["state"] == "silent":
            detail += f" depuis {int(item['silent_for_s'])} s, worker vivant"
        if item["fraction"] is not None and item["state"] != "lost":
            detail += f", {round(item['fraction'] * 100)} %"
        parts.append(f"En cours : {item['title']} ({detail})")
    if retries:
        parts.append(f"Reprises : {retries}")
    if failed:
        parts.append(f"Échecs : {', '.join(failed)}")
    cost = (f"Coût externe calculé {costs['computed']} {costs['currency']}, "
            f"réservé {costs['reserved']}, plafond {costs['maximum']}")
    if costs["unknown"]:
        cost += f", {costs['unknown']} appel(s) au coût inconnu"
    if costs["local_calls"]:
        cost += f" ; {costs['local_calls']} appel(s) local(aux)"
    parts.append(cost)
    if upcoming:
        parts.append(f"Prochain : {upcoming[0]}")
    started = _aware(run.started_at) or _aware(run.created_at) or now
    return {"message": ". ".join(parts) + ".", "status": run.status, **figures,
            "running": running, "next": upcoming[:3], "retries": retries,
            "costs": costs, "elapsed_s": round((now - started).total_seconds(), 1)}


def _due(elapsed: timedelta, cadence: float) -> bool:
    """Fire slightly early so the cadence is an upper bound ("at most every N s")
    despite the supervisor loop period and transaction time."""
    settings = get_wf_settings()
    margin = min(2 * settings.supervisor_interval_seconds + 0.5, cadence * 0.05)
    return elapsed.total_seconds() >= cadence - margin


async def supervise(factory: async_sessionmaker[AsyncSession]) -> None:
    """Recover expired leases, settle cooperative states, heartbeat, summarise, finish runs."""
    from app.domain.worldfactory import ledger

    settings = get_wf_settings()
    now = utcnow()
    async with factory() as db:
        expired = (
            await db.execute(
                select(Task).where(Task.status.in_(IN_FLIGHT), Task.lease_expires_at < now)
                .with_for_update(skip_locked=True)
            )
        ).scalars().all()
        for task in expired:
            run = await db.get(Run, task.run_id)
            if task.lease_owner and task.lease_owner.startswith("remote:"):
                log.warning("remote worker %s lost task %s", task.lease_owner, task.id)
            branch = await journal.lock_branch(db, run.branch_id, run.tenant_id)
            task.lease_owner = None
            task.lease_expires_at = None
            if run.status in ("cancelling", "cancelled"):
                task.status = "cancelled"
                task.finished_at = now
            elif task.attempts < task.max_attempts:
                task.status = "queued"
                task.available_at = now
            else:
                task.status = "failed"
                task.finished_at = now
                task.error = "lease expired too many times"
            await journal.append_event(
                db, branch, "task.failed",
                {"title": task.title, "error": "worker lease expired",
                 "will_retry": task.status == "queued", "attempt": task.attempts,
                 "has_checkpoint": task.checkpoint is not None},
                run_id=run.id, task_id=task.id)
            if task.status == "failed":
                await _skip_dependents(db, branch, run.id, task)
        await db.commit()

    async with factory() as db:
        active = (
            await db.execute(
                select(Run).where(Run.status.in_(("queued", "running", "pausing", "cancelling")))
                .with_for_update(skip_locked=True)
            )
        ).scalars().all()
        for run in active:
            tasks = list((await db.execute(select(Task).where(Task.run_id == run.id))).scalars())
            in_flight = any(t.status in IN_FLIGHT for t in tasks)
            if run.status == "pausing" and not in_flight:
                branch = await journal.lock_branch(db, run.branch_id, run.tenant_id)
                run.status = "paused"
                await journal.append_event(db, branch, "run.paused", {"reason": "user"},
                                           run_id=run.id)
                continue
            if run.status == "cancelling" and not in_flight:
                branch = await journal.lock_branch(db, run.branch_id, run.tenant_id)
                await _finish_cancel(db, branch, run)
                continue
            if tasks and all(t.status in TERMINAL_TASK for t in tasks):
                if any(t.status == "blocked" for t in tasks):
                    continue  # waits for resume/cancel (block_task set the run status)
                branch = await journal.lock_branch(db, run.branch_id, run.tenant_id)
                failed = [t for t in tasks if t.status == "failed"]
                run.status = "failed" if failed else "succeeded"
                run.error = failed[0].error if failed else None
                run.finished_at = now
                if branch.active_mutation_run == run.id:
                    branch.active_mutation_run = None
                figures = progress_figures(tasks)
                await journal.append_event(
                    db, branch, "run.completed",
                    {"status": run.status, "work_head": branch.work_head,
                     "stable_head": branch.stable_head,
                     "accepted_weight": figures["accepted_weight"],
                     "total_weight": figures["total_weight"],
                     "skipped_tasks": sum(1 for t in tasks if t.status == "skipped"),
                     "external_cost": await ledger.run_cost_brief(db, run)},
                    run_id=run.id)
                continue
            if run.status in ("queued", "running") and not in_flight:
                if await _block_if_no_worker(db, run, tasks, now):
                    continue
            if run.status not in ("running", "pausing", "cancelling"):
                continue
            last_beat = _aware(run.last_heartbeat_at) or _aware(run.started_at) or now
            started = _aware(run.started_at) or _aware(run.created_at) or now
            last_summary = _aware(run.last_summary_at) or started
            beat_due = _due(now - last_beat, settings.heartbeat_seconds)
            summary_due = _due(now - last_summary, settings.summary_seconds)
            if not (beat_due or summary_due):
                continue
            branch = await journal.lock_branch(db, run.branch_id, run.tenant_id)
            if beat_due:
                run.last_heartbeat_at = now
                figures = progress_figures(tasks)
                await journal.append_event(
                    db, branch, "run.heartbeat",
                    {"tasks_done": figures["tasks_done"], "tasks_total": figures["tasks_total"],
                     "in_flight": in_flight,
                     "tasks": [{"task_id": t.id, "title": t.title, **liveness(t, now)}
                               for t in tasks if t.status in IN_FLIGHT]},
                    run_id=run.id)
            if summary_due:
                run.last_summary_at = now
                costs = await ledger.run_cost_brief(db, run)
                await journal.append_event(db, branch, "run.summary",
                                           summary_payload(run, tasks, costs, now),
                                           run_id=run.id)
        await db.commit()


async def live_capabilities(db: AsyncSession, now: datetime) -> list[tuple[set[str], str | None]]:
    """(capabilities, tenant scope) of every worker seen recently. Remote agents
    poll every few seconds; local workers touch at each heartbeat."""
    settings = get_wf_settings()
    window = max(3 * settings.heartbeat_seconds, 30.0)
    rows = (
        await db.execute(select(Worker).where(Worker.status == "active",
                                              Worker.last_seen_at >= now - timedelta(seconds=window)))
    ).scalars().all()
    return [(set(w.capabilities or []), w.tenant_id) for w in rows]


async def _block_if_no_worker(db: AsyncSession, run: Run, tasks: list[Task],
                              now: datetime) -> bool:
    """A ready task needs a capability no live worker offers (e.g. Blender on a
    PC that is off): block the run with an explicit reason after a grace delay,
    instead of leaving it queued forever. CPU work is never blocked here: the
    server worker running is an operations matter, reported by /workers."""
    settings = get_wf_settings()
    by_id = {t.id: t for t in tasks}
    live = None
    for task in sorted(tasks, key=lambda t: t.position):
        if task.status != "queued" or task.capability == "cpu":
            continue
        deps = [by_id.get(d) for d in task.depends_on or []]
        if any(d is None or d.status != "succeeded" for d in deps):
            continue
        ready_since = max([_aware(task.available_at) or now, _aware(run.created_at) or now,
                           *[_aware(d.finished_at) or now for d in deps]])
        if (now - ready_since).total_seconds() < settings.no_worker_grace_seconds:
            continue
        if live is None:
            live = await live_capabilities(db, now)
        if any(task.capability in caps and scope in (None, run.tenant_id)
               for caps, scope in live):
            continue
        branch = await journal.lock_branch(db, run.branch_id, run.tenant_id)
        labels = {"blender": "Blender", "browser": "navigateur (QA visuelle)"}
        message = (f"Aucun worker « {labels.get(task.capability, task.capability)} » "
                   f"connecté depuis {settings.no_worker_grace_seconds:.0f} s : lancez l'agent "
                   "sur le PC puis « Reprendre », ou annulez.")
        task.status = "blocked"
        task.finished_at = now
        task.error = f"no_worker: {message}"
        payload = {"title": task.title, "code": "no_worker", "message": message,
                   "details": {"capability": task.capability}}
        await journal.append_event(db, branch, "task.blocked", payload, run_id=run.id,
                                   task_id=task.id)
        run.status = "blocked"
        run.blocked_reason = f"no_worker: {message}"[:2000]
        await journal.append_event(db, branch, "run.blocked", payload, run_id=run.id)
        return True
    return False


# ---------------------------------------------------------------------- worker

def worker_versions() -> dict:
    import platform
    import sys

    from app.domain.worldfactory.generators import greybox

    return {"python": sys.version.split()[0], "platform": platform.platform(),
            "greybox": greybox.GENERATOR_VERSION}


async def register_worker(factory: async_sessionmaker[AsyncSession], worker_id: str,
                          capabilities: list[str], concurrency: int) -> None:
    async with factory() as db:
        worker = await db.get(Worker, worker_id)
        if worker is None:
            worker = Worker(id=worker_id, hostname=socket.gethostname(), pid=os.getpid())
            db.add(worker)
        worker.capabilities = capabilities
        worker.versions = worker_versions()
        worker.max_concurrency = concurrency
        worker.status = "active"
        worker.last_seen_at = utcnow()
        await db.commit()


async def touch_remote_worker(db: AsyncSession, worker_id: str, *, tenant_id: str, label: str,
                              capabilities: list[str], versions: dict,
                              concurrency: int) -> None:
    """Register / refresh a remote agent (no hostname or pid of the user's PC)."""
    worker = await db.get(Worker, worker_id)
    if worker is None:
        worker = Worker(id=worker_id, hostname="remote", pid=0, kind="remote",
                        tenant_id=tenant_id)
        db.add(worker)
    worker.kind = "remote"
    worker.tenant_id = tenant_id
    worker.label = label[:80]
    worker.capabilities = capabilities
    worker.versions = versions
    worker.max_concurrency = concurrency
    worker.status = "active"
    worker.last_seen_at = utcnow()


async def touch_worker(factory: async_sessionmaker[AsyncSession], worker_id: str,
                       status: str = "active") -> None:
    async with factory() as db:
        worker = await db.get(Worker, worker_id)
        if worker is not None:
            worker.last_seen_at = utcnow()
            worker.status = status
            await db.commit()


async def execute(factory: async_sessionmaker[AsyncSession], handlers: dict[str, Handler],
                  ctx: TaskContext) -> None:
    """Run one claimed task: handler beside a control loop (cancel, lease, timeout)."""
    settings = get_wf_settings()
    worker_id = ctx.worker_id
    handler = handlers.get(ctx.handler)
    if handler is None:
        await fail_task(factory, ctx, f"no handler for {ctx.handler}", retryable=False,
                        worker_id=worker_id)
        return
    loop = asyncio.get_running_loop()
    deadline = loop.time() + ctx.timeout_seconds
    work = asyncio.ensure_future(handler(factory, ctx))

    async def stop_work() -> None:
        work.cancel()
        with contextlib.suppress(BaseException):
            await work

    try:
        while True:
            done, _ = await asyncio.wait({work}, timeout=settings.control_poll_seconds)
            if done:
                break
            if loop.time() >= deadline:
                await stop_work()
                await fail_task(factory, ctx, f"timeout after {ctx.timeout_seconds}s "
                                "(process terminated)", retryable=True, worker_id=worker_id)
                return
            try:
                state = await control_check(factory, ctx, worker_id)
            except Exception:  # noqa: BLE001 — a DB hiccup must not kill the task
                log.exception("control check failed for task %s", ctx.task_id)
                continue
            if state == "cancel":
                await stop_work()
                await cancel_inflight(factory, ctx, "run_cancelled", worker_id=worker_id)
                return
            if state == "lost":
                await stop_work()
                log.warning("lease lost for task %s; result dropped", ctx.task_id)
                return
    except asyncio.CancelledError:
        # Worker shutdown: stop the work and hand the task back immediately.
        await stop_work()
        await asyncio.shield(fail_task(factory, ctx, "worker stopped", retryable=True,
                                       worker_id=worker_id))
        raise

    try:
        outcome = work.result()
    except TaskBlocked as exc:
        await block_task(factory, ctx, exc, worker_id=worker_id)
        return
    except WFError as exc:
        await fail_task(factory, ctx, f"{exc.code}: {exc.message}", retryable=False,
                        worker_id=worker_id)
        return
    except Exception as exc:  # noqa: BLE001 — a broken handler must not kill the loop
        log.exception("task %s failed", ctx.task_id)
        await fail_task(factory, ctx, f"{type(exc).__name__}: {exc}", retryable=True,
                        worker_id=worker_id)
        return
    try:
        await complete_task(factory, ctx, outcome, worker_id=worker_id)
    except WFError as exc:
        if exc.code == "stale_lease":
            log.warning("dropped stale result for task %s", ctx.task_id)
        else:
            await fail_task(factory, ctx, f"{exc.code}: {exc.message}", retryable=False,
                            worker_id=worker_id)


async def execute_one(factory: async_sessionmaker[AsyncSession],
                      handlers: dict[str, Handler], worker_id: str = WORKER_ID) -> bool:
    """Claim and execute one task. Returns True if a task was processed."""
    ctx = await claim_task(factory, worker_id)
    if ctx is None:
        return False
    await execute(factory, handlers, ctx)
    return True


async def supervisor_loop(factory: async_sessionmaker[AsyncSession], stop: asyncio.Event,
                          worker_id: str) -> None:
    settings = get_wf_settings()
    last_touch = 0.0
    loop = asyncio.get_running_loop()
    while not stop.is_set():
        try:
            await supervise(factory)
            if loop.time() - last_touch >= settings.heartbeat_seconds:
                await touch_worker(factory, worker_id)
                last_touch = loop.time()
        except Exception:  # noqa: BLE001
            log.exception("supervisor error")
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=settings.supervisor_interval_seconds)


async def serve(factory: async_sessionmaker[AsyncSession], handlers: dict[str, Handler],
                stop: asyncio.Event, *, worker_id: str = WORKER_ID,
                capabilities: list[str] | None = None, concurrency: int | None = None) -> None:
    """Worker process main loop: independent supervisor + N concurrent executors."""
    settings = get_wf_settings()
    capabilities = capabilities or worker_capabilities()
    concurrency = max(1, concurrency or settings.worker_concurrency)
    await register_worker(factory, worker_id, capabilities, concurrency)
    log.info("World Factory worker %s started (%s, x%d)", worker_id, capabilities, concurrency)
    halt = asyncio.Event()  # our own signal: the caller's event is never modified
    supervisor = asyncio.create_task(supervisor_loop(factory, halt, worker_id))
    in_flight: set[asyncio.Task] = set()
    try:
        while not stop.is_set():
            try:
                while len(in_flight) < concurrency:
                    ctx = await claim_task(factory, worker_id, capabilities)
                    if ctx is None:
                        break
                    in_flight.add(asyncio.create_task(execute(factory, handlers, ctx)))
            except Exception:  # noqa: BLE001
                log.exception("claim error")
            stopper = asyncio.ensure_future(stop.wait())
            await asyncio.wait({*in_flight, stopper}, timeout=settings.worker_poll_seconds,
                               return_when=asyncio.FIRST_COMPLETED)
            stopper.cancel()
            for finished in [t for t in in_flight if t.done()]:
                in_flight.discard(finished)
                if not finished.cancelled() and finished.exception():
                    log.error("executor crashed: %r", finished.exception())
    finally:
        for running in in_flight:
            running.cancel()
        await asyncio.gather(*in_flight, return_exceptions=True)
        halt.set()
        await asyncio.gather(supervisor, return_exceptions=True)
        with contextlib.suppress(Exception):
            await touch_worker(factory, worker_id, status="stopped")
        log.info("World Factory worker %s stopped", worker_id)
