"""M3 gate: supervisor/DAG, CPU worker, cost ledger and model gateway.

AT-05 (silent worker heartbeats + summaries, cancel, crash recovery from a
checkpoint without double commit or double spend), AT-08 (fence), AT-11
(LOCAL_ONLY never calls a paid provider, concurrent reservations under a cap,
unknown usage, missing rate, overrun, provider timeout, cost per task/model).
No real provider is called: the paid provider is synthetic and test-only.
"""

import asyncio
import contextlib
import time
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, update

from app.core.database import SessionLocal
from app.domain.worldfactory.planner import skills
from app.domain.worldfactory import cpu, gateway, journal, ledger
from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.diagnostics import diag_cpu, diag_model
from app.domain.worldfactory.errors import WFError
from app.domain.worldfactory.handlers import HANDLERS
from app.domain.worldfactory.models import (
    Branch,
    BudgetScope,
    Event,
    ModelCall,
    ModelRate,
    Run,
    Task,
    utcnow,
)
from app.domain.worldfactory.runs import (
    TaskOutcome,
    add_run,
    claim_task,
    execute,
    normalize_plan,
    serve,
    supervise,
)
from tests.domain.conftest import IS_POSTGRES, drain_worker, make_user
from tests.domain.test_m2 import base_url, built_world

pytestmark = pytest.mark.anyio
RATES = {"input_uncached": "0.000002", "input_cached": "0.0000002", "output": "0.000008"}
BOUND = Decimal("0.012")  # 2000 x 0.000002 + 1000 x 0.000008


@pytest.fixture
def fast(monkeypatch):
    """Short cadences so that minutes of supervision fit in seconds."""
    settings = get_wf_settings()
    for name, value in {
        "heartbeat_seconds": 0.3, "summary_seconds": 0.8, "silence_seconds": 0.4,
        "supervisor_interval_seconds": 0.05, "control_poll_seconds": 0.05,
        "progress_event_min_seconds": 0.1, "worker_poll_seconds": 0.05,
        "diagnostics": True, "mock_providers": True, "allow_synthetic_rates": True,
        "provider_timeout_seconds": 0.3, "tenant_budget_cap": "1",
    }.items():
        monkeypatch.setattr(settings, name, value)
    gateway.reset_registry()
    yield settings
    gateway.reset_registry()


@contextlib.asynccontextmanager
async def running_worker(worker_id: str = "w-test", concurrency: int = 2):
    stop = asyncio.Event()
    task = asyncio.create_task(serve(SessionLocal, HANDLERS, stop, worker_id=worker_id,
                                     concurrency=concurrency))
    try:
        yield
    finally:
        stop.set()
        await asyncio.wait_for(task, 30)


async def wait_for(predicate, timeout: float = 30.0, interval: float = 0.05):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = await predicate()
        if value:
            return value
        await asyncio.sleep(interval)
    raise AssertionError("condition not reached in time")


async def run_status(run_id: str) -> str:
    async with SessionLocal() as db:
        return (await db.execute(select(Run.status).where(Run.id == run_id))).scalar_one()


async def run_events(run_id: str) -> list[Event]:
    async with SessionLocal() as db:
        return list((await db.execute(select(Event).where(Event.run_id == run_id)
                                      .order_by(Event.seq))).scalars())


async def tasks_of(run_id: str) -> dict[str, Task]:
    async with SessionLocal() as db:
        rows = (await db.execute(select(Task).where(Task.run_id == run_id))).scalars().all()
    return {t.key: t for t in rows}


async def calls_of(run_id: str) -> list[ModelCall]:
    async with SessionLocal() as db:
        return list((await db.execute(select(ModelCall).where(ModelCall.run_id == run_id)
                                      .order_by(ModelCall.created_at))).scalars())


async def seed_rate(synthetic: bool = True) -> None:
    async with SessionLocal() as db:
        db.add(ModelRate(rate_id="test-rate-v1", provider="mock-paid", model="synthetic-test",
                         currency="USD", unit_prices=RATES, synthetic=synthetic,
                         effective_from=utcnow() - timedelta(days=1)))
        await db.commit()


async def diagnostic(client, headers, ids, **body) -> str:
    response = await client.post(f"{base_url(ids)}/diagnostics", json=body, headers=headers)
    assert response.status_code == 202, response.text
    return response.json()["run_id"]


async def model_run(ids: dict, mock: str | None, *, mode: str = "HYBRID_CAPPED",
                    maximum: str = "1") -> str:
    """A run with a single gateway step (local call, then optional external call)."""
    async with SessionLocal() as db:
        branch = await journal.lock_branch(db, ids["branch_id"], ids["tenant_id"])
        external = {"mock": mock} if mock else None
        run, _ = await add_run(
            db, branch, kind="diagnostic",
            plan=[{"key": "model", "handler": "diag.model", "title": "Passerelle"}],
            budget={"mode": mode, "currency": "USD", "maximum": maximum},
            inputs={"diag": {"external_call": external}})
        await db.commit()
        return run.id


async def tenant_of(ids: dict) -> dict:
    async with SessionLocal() as db:
        branch = await db.get(Branch, ids["branch_id"])
    return {**ids, "tenant_id": branch.tenant_id}


def mock_provider() -> gateway.SyntheticPaidProvider:
    return gateway.registry()["mock-paid"]  # type: ignore[return-value]


# ----------------------------------------------------------------------- DAG

def test_plan_is_validated_and_topologically_ordered():
    steps = normalize_plan([
        {"key": "c", "handler": "h", "title": "C", "depends_on": ["a", "b"]},
        {"key": "a", "handler": "h", "title": "A"},
        {"key": "b", "handler": "h", "title": "B", "depends_on": ["a"]},
    ])
    assert [s["key"] for s in steps] == ["a", "b", "c"]
    linear = normalize_plan([("greybox.terrain", "T", 2), ("greybox.volumes", "V", 3)])
    assert linear[1]["depends_on"] == ["terrain"]
    for bad in ([{"key": "a", "handler": "h", "title": "A", "depends_on": ["b"]},
                 {"key": "b", "handler": "h", "title": "B", "depends_on": ["a"]}],
                [{"key": "a", "handler": "h", "title": "A", "depends_on": ["zz"]}],
                [{"key": "a", "handler": "h", "title": "A"},
                 {"key": "a", "handler": "h", "title": "A2"}]):
        with pytest.raises(WFError) as exc:
            normalize_plan(bad)
        assert exc.value.code == "invalid_plan"


async def test_failure_skips_dependents_and_parallel_branch_still_runs(client, fast, monkeypatch):
    # Synthetic test handlers (t.*) are not approved skills (D033): bypass the registry.
    monkeypatch.setattr(skills, "check_plan", lambda steps: None)
    _, headers = await make_user("dag@test.dev")
    ids = await tenant_of(await built_world(client, headers))

    async def ok(factory, ctx):
        return TaskOutcome(result={"key": ctx.key})

    async def broken(factory, ctx):
        raise WFError(422, "bad_input", "deterministic failure")

    handlers = {"t.ok": ok, "t.fail": broken}
    async with SessionLocal() as db:
        branch = await journal.lock_branch(db, ids["branch_id"], ids["tenant_id"])
        run, _ = await add_run(db, branch, kind="diagnostic", plan=[
            {"key": "a", "handler": "t.fail", "title": "A"},
            {"key": "b", "handler": "t.ok", "title": "B", "depends_on": ["a"]},
            {"key": "c", "handler": "t.ok", "title": "C"},
            {"key": "d", "handler": "t.ok", "title": "D", "depends_on": ["b", "c"]},
        ], budget={"mode": "LOCAL_ONLY", "currency": "USD", "maximum": "0"}, inputs={})
        await db.commit()
    # a and c are both ready: two workers claim them at the same time.
    first = await claim_task(SessionLocal, "w1")
    second = await claim_task(SessionLocal, "w2")
    assert {first.key, second.key} == {"a", "c"}
    assert await claim_task(SessionLocal, "w3") is None  # b and d wait for dependencies
    await asyncio.gather(execute(SessionLocal, handlers, first),
                         execute(SessionLocal, handlers, second))
    await supervise(SessionLocal)
    tasks = await tasks_of(run.id)
    assert {k: t.status for k, t in tasks.items()} == {
        "a": "failed", "b": "skipped", "c": "succeeded", "d": "skipped"}
    assert await run_status(run.id) == "failed"
    completed = [e for e in await run_events(run.id) if e.type == "run.completed"]
    assert completed[0].payload["skipped_tasks"] == 2
    async with SessionLocal() as db:
        assert (await db.get(Branch, ids["branch_id"])).active_mutation_run is None


async def test_task_timeout_terminates_handler(client, fast, monkeypatch):
    # Synthetic test handlers (t.*) are not approved skills (D033): bypass the registry.
    monkeypatch.setattr(skills, "check_plan", lambda steps: None)
    _, headers = await make_user("timeout@test.dev")
    ids = await tenant_of(await built_world(client, headers))
    finished = []

    async def slow(factory, ctx):
        await asyncio.sleep(30)
        finished.append(ctx.task_id)
        return TaskOutcome()

    async with SessionLocal() as db:
        branch = await journal.lock_branch(db, ids["branch_id"], ids["tenant_id"])
        run, tasks = await add_run(db, branch, kind="diagnostic", plan=[
            {"key": "slow", "handler": "t.slow", "title": "Lent", "timeout_seconds": 1}],
            budget={"mode": "LOCAL_ONLY", "currency": "USD", "maximum": "0"}, inputs={})
        tasks[0].max_attempts = 1
        await db.commit()
    started = time.monotonic()
    ctx = await claim_task(SessionLocal, "w1")
    await execute(SessionLocal, {"t.slow": slow}, ctx)
    assert time.monotonic() - started < 5
    task = (await tasks_of(run.id))["slow"]
    assert task.status == "failed" and "timeout after 1s" in task.error
    assert finished == []


# --------------------------------------------------------- AT-05 supervision

async def test_silent_worker_gets_heartbeats_and_summaries(client, fast):
    _, headers = await make_user("silent@test.dev")
    ids = await built_world(client, headers)
    run_id = await diagnostic(client, headers, ids, seconds=3, silent=True)
    async with running_worker():
        await wait_for(lambda: _status_in(run_id, {"succeeded", "failed"}), timeout=90)
    assert await run_status(run_id) == "succeeded"
    events = await run_events(run_id)
    seqs = [e.seq for e in events]
    assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
    beats = [e for e in events if e.type == "run.heartbeat"]
    silent_beats = [b for b in beats
                    if any(t["state"] == "silent" for t in b.payload["tasks"])]
    assert silent_beats, "the supervisor must report the silent task while the worker is alive"
    assert all(t["worker"] == "w-test" for b in silent_beats for t in b.payload["tasks"])
    summaries = [e for e in events if e.type == "run.summary"]
    assert len(summaries) >= 2
    assert any("silencieux" in s.payload["message"] for s in summaries)
    assert all("Coût externe calculé 0 USD" in s.payload["message"] for s in summaries)
    gaps = [(b.occurred_at - a.occurred_at).total_seconds()
            for a, b in zip(summaries, summaries[1:])]
    assert max(gaps) <= fast.summary_seconds + 1.0
    # The silent step emitted no progress; the other CPU step did.
    tasks = await tasks_of(run_id)
    progress_tasks = {e.task_id for e in events if e.type == "task.progress"}
    assert tasks["cpu_a"].id not in progress_tasks and tasks["cpu_b"].id in progress_tasks
    assert tasks["cpu_a"].result["silent"] is True
    assert tasks["model"].result["local"]["intent"]["fields"]


async def _status_in(run_id: str, statuses: set[str]) -> bool:
    return await run_status(run_id) in statuses


async def test_cancel_kills_running_cpu_process(client, fast):
    _, headers = await make_user("cancel@test.dev")
    ids = await built_world(client, headers)
    run_id = await diagnostic(client, headers, ids, seconds=60, silent=True)
    async with running_worker():
        async def cpu_running():
            tasks = await tasks_of(run_id)
            return tasks["cpu_a"].status == "running"

        await wait_for(cpu_running)
        await asyncio.sleep(1.0)  # the child process is computing
        started = time.monotonic()
        response = await client.post(f"/api/wf/v1/runs/{run_id}/commands",
                                     json={"command": "cancel"}, headers=headers)
        assert response.json()["status"] == "cancelling"
        await wait_for(lambda: _status_in(run_id, {"cancelled"}), timeout=15)
        elapsed = time.monotonic() - started
    assert elapsed < 5, elapsed
    tasks = await tasks_of(run_id)
    assert tasks["cpu_a"].status == "cancelled" and tasks["model"].status == "cancelled"
    types = [e.type for e in await run_events(run_id)]
    assert "task.cancelled" in types and types[-1] == "run.cancelled"


async def test_crash_resumes_from_checkpoint_without_double_commit(client, fast):
    _, headers = await make_user("crash@test.dev")
    ids = await built_world(client, headers)
    run_id = await diagnostic(client, headers, ids, seconds=3, checkpoint_every_s=0.3)
    ctx = await claim_task(SessionLocal, "w-crashing")
    assert ctx.key == "cpu_a"
    work = asyncio.create_task(diag_cpu(SessionLocal, ctx))

    async def has_checkpoint():
        return (await tasks_of(run_id))["cpu_a"].checkpoint

    checkpoint = await wait_for(has_checkpoint)
    work.cancel()  # crash: process killed, nothing written by the dead worker
    with contextlib.suppress(asyncio.CancelledError):
        await work
    async with SessionLocal() as db:
        await db.execute(update(Task).where(Task.id == ctx.task_id)
                         .values(lease_expires_at=utcnow() - timedelta(seconds=1)))
        await db.commit()
    await supervise(SessionLocal)  # lease recovery -> requeued
    await drain_worker()
    assert await run_status(run_id) == "succeeded"
    task = (await tasks_of(run_id))["cpu_a"]
    assert task.attempts == 2
    assert task.result["resumed_from"] >= checkpoint["i"] > 0
    total = task.inputs["diag"]["steps"]["cpu_a"]["iterations"]
    expected = await asyncio.to_thread(cpu.sha_chain_local, "diag:cpu_a", total)
    assert task.result["digest"] == expected  # resumed computation is exact
    events = await run_events(run_id)
    completed = [e for e in events if e.type == "task.completed" and e.task_id == task.id]
    assert len(completed) == 1
    assert any(e.type == "task.failed" and e.payload["error"] == "worker lease expired"
               and e.payload["has_checkpoint"] for e in events)
    assert any(e.type == "task.started" and e.payload["resumed_from_checkpoint"]
               for e in events)


async def test_two_expired_leases_of_one_branch_recover_in_one_pass(client, fast):
    """Real crash (worker killed with two parallel tasks in flight): one supervisor
    pass requeues both, with contiguous event sequences."""
    _, headers = await make_user("twocrash@test.dev")
    ids = await built_world(client, headers)
    run_id = await diagnostic(client, headers, ids, seconds=1)
    first = await claim_task(SessionLocal, "w-killed")
    second = await claim_task(SessionLocal, "w-killed")
    assert {first.key, second.key} == {"cpu_a", "cpu_b"}
    async with SessionLocal() as db:
        await db.execute(update(Task).where(Task.run_id == run_id, Task.status == "running")
                         .values(lease_expires_at=utcnow() - timedelta(seconds=1)))
        await db.commit()
    await supervise(SessionLocal)
    tasks = await tasks_of(run_id)
    assert tasks["cpu_a"].status == tasks["cpu_b"].status == "queued"
    async with SessionLocal() as db:
        seqs = (await db.execute(select(Event.seq).where(Event.branch_id == ids["branch_id"])
                                 .order_by(Event.seq))).scalars().all()
    assert seqs == list(range(1, len(seqs) + 1))
    await drain_worker()
    assert await run_status(run_id) == "succeeded"


async def test_stale_worker_cannot_write_progress_or_checkpoint(client, fast):
    from app.domain.worldfactory.runs import report_progress, save_checkpoint

    _, headers = await make_user("fence@test.dev")
    ids = await built_world(client, headers)
    run_id = await diagnostic(client, headers, ids, seconds=1)
    ctx = await claim_task(SessionLocal, "w-old")
    async with SessionLocal() as db:
        await db.execute(update(Task).where(Task.id == ctx.task_id)
                         .values(lease_expires_at=utcnow() - timedelta(seconds=1)))
        await db.commit()
    await supervise(SessionLocal)
    claimed = [await claim_task(SessionLocal, "w-new"), await claim_task(SessionLocal, "w-new")]
    fresh = next(c for c in claimed if c and c.task_id == ctx.task_id)
    assert fresh.fence == ctx.fence + 1
    assert await save_checkpoint(SessionLocal, ctx, {"i": 1}) is False
    await report_progress(SessionLocal, ctx, 0.5, "stale")
    task = (await tasks_of(run_id))[ctx.key]
    assert task.checkpoint is None and task.lease_owner == "w-new"


async def test_worker_registry(client, fast):
    _, headers = await make_user("workers@test.dev")
    async with running_worker(worker_id="w-registry"):
        await asyncio.sleep(0.2)
        items = (await client.get("/api/wf/v1/workers", headers=headers)).json()["items"]
        mine = next(w for w in items if w["worker_id"] == "w-registry")
        assert mine["status"] == "active" and mine["capabilities"] == ["cpu"]
        assert mine["max_concurrency"] == 2
    items = (await client.get("/api/wf/v1/workers", headers=headers)).json()["items"]
    assert next(w for w in items if w["worker_id"] == "w-registry")["status"] == "stopped"


async def test_diagnostics_disabled_by_default(client):
    _, headers = await make_user("nodiag@test.dev")
    ids = await built_world(client, headers)
    response = await client.post(f"{base_url(ids)}/diagnostics", json={}, headers=headers)
    assert response.status_code == 404


# ------------------------------------------------------------- AT-11 budget

def test_usage_fixture_cost_is_exact():
    rate = ModelRate(unit_prices=RATES)
    provider = gateway.SyntheticPaidProvider()
    quantities = provider.normalize({"input_tokens": 1000, "cache_read_input_tokens": 4000,
                                     "output_tokens": 500})
    assert gateway.price(rate, quantities) == Decimal("0.0068")
    assert provider.normalize({"input_tokens": 1, "server_tool_use": {}}) is None
    assert gateway.price(rate, {"images": 1}) is None  # no price => unknown, never 0
    with pytest.raises(TypeError):
        ledger.money(0.1)


async def test_money_is_exact_in_storage(client):
    user, _ = await make_user("money@test.dev")
    async with SessionLocal() as db:
        from app.domain.worldfactory.models import Tenant

        tenant = Tenant(name="t")
        db.add(tenant)
        await db.flush()
        db.add(BudgetScope(tenant_id=tenant.id, kind="tenant", ref=tenant.id,
                           cap=Decimal("0.0000002")))
        await db.commit()
    async with SessionLocal() as db:
        scope = (await db.execute(select(BudgetScope))).scalar_one()
        assert scope.cap == Decimal("0.0000002") and isinstance(scope.cap, Decimal)


async def test_local_only_never_calls_the_paid_provider(client, fast):
    _, headers = await make_user("local@test.dev")
    ids = await built_world(client, headers)
    await seed_rate()
    run_id = await diagnostic(client, headers, ids, seconds=1,
                              external_call={"mock": "ok"})
    await drain_worker()
    assert await run_status(run_id) == "blocked"
    assert mock_provider().calls == 0
    blocked = [e for e in await run_events(run_id) if e.type == "budget.blocked"]
    assert blocked[0].payload["reason"] == "local_only"
    assert blocked[0].payload["provider_called"] is False
    costs = (await client.get(f"/api/wf/v1/runs/{run_id}/costs", headers=headers)).json()
    assert costs["computed"] == "0" and costs["refused_calls"] == 1 and costs["local_calls"] == 1
    run = (await client.get(f"/api/wf/v1/runs/{run_id}", headers=headers)).json()
    assert run["status"] == "blocked" and run["blocked_reason"].startswith("local_only")
    # The branch stays locked while the run waits for a decision.
    head = (await client.get(f"{base_url(ids)}/snapshot", headers=headers)).json()["revision_id"]
    edit = await client.post(f"{base_url(ids)}/edits", headers={
        **headers, "Idempotency-Key": str(uuid.uuid4())}, json={
        "base_revision": head, "entity_id": "x", "prompt": "bleu",
        "scope": "instance", "budget": {"mode": "LOCAL_ONLY", "currency": "USD",
                                        "maximum": "0"}})
    assert edit.status_code == 409 and edit.json()["code"] == "branch_busy"
    # Resume re-evaluates the policy: still refused, still not called.
    await client.post(f"/api/wf/v1/runs/{run_id}/commands", json={"command": "resume"},
                      headers=headers)
    await drain_worker()
    assert await run_status(run_id) == "blocked" and mock_provider().calls == 0
    cancelled = await client.post(f"/api/wf/v1/runs/{run_id}/commands",
                                  json={"command": "cancel"}, headers=headers)
    assert cancelled.json()["status"] == "cancelled"
    async with SessionLocal() as db:
        assert (await db.get(Branch, ids["branch_id"])).active_mutation_run is None


async def test_settled_call_is_replayed_not_rebilled_after_crash(client, fast):
    _, headers = await make_user("replay@test.dev")
    ids = await tenant_of(await built_world(client, headers))
    await seed_rate()
    run_id = await model_run(ids, "ok")
    ctx = await claim_task(SessionLocal, "w-crashing")
    await diag_model(SessionLocal, ctx)  # paid call settled, then the worker dies
    assert mock_provider().calls == 1
    async with SessionLocal() as db:
        await db.execute(update(Task).where(Task.id == ctx.task_id)
                         .values(lease_expires_at=utcnow() - timedelta(seconds=1)))
        await db.commit()
    await supervise(SessionLocal)
    await drain_worker()
    assert await run_status(run_id) == "succeeded"
    assert mock_provider().calls == 1  # replayed from the ledger
    calls = await calls_of(run_id)
    assert [(c.provider, c.status) for c in calls] == [("local-rules", "settled"),
                                                       ("mock-paid", "settled")]
    paid = calls[1]
    assert paid.computed == Decimal("0.006") and paid.reserved == BOUND
    costs = (await client.get(f"/api/wf/v1/runs/{run_id}/costs", headers=headers)).json()
    assert costs["computed"] == "0.006" and costs["reserved"] == "0"
    assert {s["kind"]: s["available"] for s in costs["scopes"]} == {"tenant": "0.994",
                                                                     "run": "0.994"}
    assert costs["by_model"][1] == {"model": "mock-paid/synthetic-test", "calls": 1,
                                    "local_calls": 0, "computed": "0.006"}


@pytest.mark.skipif(not IS_POSTGRES, reason="row locks need PostgreSQL (WF_TEST_DATABASE_URL)")
async def test_concurrent_reservations_cannot_exceed_the_cap(client, fast, monkeypatch):
    monkeypatch.setattr(fast, "tenant_budget_cap", "0.02")  # room for one bound only
    monkeypatch.setattr(fast, "provider_timeout_seconds", 5.0)  # "slow" answers in 0.5 s
    _, headers = await make_user("concurrent@test.dev")
    first = await tenant_of(await built_world(client, headers, seed=1))
    second = await tenant_of(await built_world(client, headers, seed=2))
    await seed_rate()
    runs = [await model_run(first, "slow"), await model_run(second, "slow")]
    contexts = [await claim_task(SessionLocal, "w1"), await claim_task(SessionLocal, "w2")]
    await asyncio.gather(*(execute(SessionLocal, HANDLERS, c) for c in contexts))
    statuses = sorted([await run_status(r) for r in runs])
    reasons = [[(e.type, e.payload.get("reason") or e.payload.get("code"))
                for e in await run_events(r) if "blocked" in e.type] for r in runs]
    assert statuses == ["blocked", "running"], reasons
    assert mock_provider().calls == 1
    paid = [c for r in runs for c in await calls_of(r) if c.provider == "mock-paid"]
    assert sorted(c.status for c in paid) == ["refused", "settled"]
    refused = next(c for c in paid if c.status == "refused")
    assert refused.reason.startswith("budget_exceeded: insufficient_budget:tenant")


async def test_provider_timeout_keeps_reservation_until_reconciled(client, fast):
    _, headers = await make_user("timeoutpay@test.dev")
    ids = await tenant_of(await built_world(client, headers))
    await seed_rate()
    run_id = await model_run(ids, "timeout")
    await drain_worker()
    run = (await client.get(f"/api/wf/v1/runs/{run_id}", headers=headers)).json()
    assert run["status"] == "blocked" and run["blocked_reason"].startswith("provider_timeout")
    costs = (await client.get(f"/api/wf/v1/runs/{run_id}/costs", headers=headers)).json()
    assert costs["unknown"] == {"count": 1, "reserved": "0.012"}
    run_scope = next(s for s in costs["scopes"] if s["kind"] == "run")
    assert run_scope["available"] == "0.988"  # never released on timeout
    # Resuming does not retry blindly: the unknown call must be reconciled first.
    await client.post(f"/api/wf/v1/runs/{run_id}/commands", json={"command": "resume"},
                      headers=headers)
    await drain_worker()
    assert await run_status(run_id) == "blocked" and mock_provider().calls == 1
    unknown = next(c for c in costs["lines"] if c["status"] == "unknown")
    reconciled = await client.post(f"/api/wf/v1/runs/{run_id}/costs/reconcile", headers=headers,
                                   json={"call_id": unknown["call_id"], "billed": "0.003",
                                         "note": "export fournisseur"})
    assert reconciled.status_code == 200, reconciled.text
    figures = reconciled.json()
    assert figures["billed"] == "0.003" and figures["unknown"]["count"] == 0
    assert next(s for s in figures["scopes"] if s["kind"] == "run")["available"] == "0.997"
    again = await client.post(f"/api/wf/v1/runs/{run_id}/costs/reconcile", headers=headers,
                              json={"call_id": unknown["call_id"], "billed": "0.004"})
    assert again.status_code == 409
    # After reconciliation a retry is a NEW potential spend (new reservation).
    await client.post(f"/api/wf/v1/runs/{run_id}/commands", json={"command": "resume"},
                      headers=headers)
    await drain_worker()
    assert mock_provider().calls == 2
    paid = [c for c in await calls_of(run_id) if c.provider == "mock-paid"]
    assert paid[1].retry_of == paid[0].id and paid[1].call_key.endswith("#1")


@pytest.mark.parametrize("mode", ["no_usage", "unmapped", "error_unknown"])
async def test_unknown_usage_blocks_and_keeps_reservation(client, fast, mode):
    _, headers = await make_user(f"{mode}@test.dev")
    ids = await tenant_of(await built_world(client, headers))
    await seed_rate()
    run_id = await model_run(ids, mode)
    await drain_worker()
    assert await run_status(run_id) == "blocked"
    paid = [c for c in await calls_of(run_id) if c.provider == "mock-paid"][0]
    assert paid.status == "unknown" and paid.reserved == BOUND and paid.computed is None


async def test_unbilled_rejection_releases_and_fails(client, fast):
    _, headers = await make_user("unbilled@test.dev")
    ids = await tenant_of(await built_world(client, headers))
    await seed_rate()
    run_id = await model_run(ids, "error_unbilled")
    await drain_worker()
    assert await run_status(run_id) == "failed"
    paid = [c for c in await calls_of(run_id) if c.provider == "mock-paid"][0]
    assert paid.status == "released"
    costs = (await client.get(f"/api/wf/v1/runs/{run_id}/costs", headers=headers)).json()
    assert next(s for s in costs["scopes"] if s["kind"] == "run")["available"] == "1"


async def test_overrun_is_recorded_in_full_and_blocks_new_calls(client, fast):
    _, headers = await make_user("overrun@test.dev")
    ids = await tenant_of(await built_world(client, headers))
    await seed_rate()
    run_id = await model_run(ids, "overrun")
    await drain_worker()
    paid = [c for c in await calls_of(run_id) if c.provider == "mock-paid"][0]
    assert paid.status == "settled" and paid.computed > paid.reserved
    assert paid.computed == Decimal("0.026")  # 1000 x 0.000002 + 3000 x 0.000008
    events = await run_events(run_id)
    assert any(e.type == "budget.blocked" and e.payload.get("overrun") for e in events)
    second = await model_run(ids, "ok")
    await drain_worker()
    assert await run_status(second) == "blocked"
    refused = [c for c in await calls_of(second) if c.provider == "mock-paid"][0]
    assert refused.reason.startswith("budget_exceeded: scope_blocked:tenant:overrun")
    assert mock_provider().calls == 1


@pytest.mark.parametrize("case", ["missing", "synthetic_refused"])
async def test_missing_or_synthetic_rate_is_refused(client, fast, monkeypatch, case):
    _, headers = await make_user(f"rate-{case}@test.dev")
    ids = await tenant_of(await built_world(client, headers))
    if case == "synthetic_refused":
        await seed_rate()
        monkeypatch.setattr(fast, "allow_synthetic_rates", False)
    run_id = await model_run(ids, "ok")
    await drain_worker()
    assert await run_status(run_id) == "blocked"
    reason = [e for e in await run_events(run_id) if e.type == "budget.blocked"][0].payload
    assert reason["reason"] == ("rate_missing" if case == "missing" else "rate_synthetic")
    assert mock_provider().calls == 0


async def test_costs_are_tenant_isolated(client, fast):
    _, owner = await make_user("owner@test.dev")
    _, other = await make_user("other@test.dev")
    ids = await built_world(client, owner)
    run_id = await diagnostic(client, owner, ids, seconds=1)
    for method, path, body in (("get", f"/api/wf/v1/runs/{run_id}/costs", None),
                               ("post", f"/api/wf/v1/runs/{run_id}/costs/reconcile",
                                {"call_id": "x", "billed": "0"})):
        response = await client.request(method.upper(), path, headers=other, json=body)
        assert response.status_code == 404


# ------------------------------------------------------- regression (M0 race)

async def test_concurrent_first_request_reuses_the_tenant_created_meanwhile(client):
    """Request B did not see the tenant, request A created it meanwhile: B must
    reuse it (was a 500: rollback expired the user -> MissingGreenlet)."""
    from app.core.models import User
    from app.domain.worldfactory.models import Tenant
    from app.domain.worldfactory.tenancy import personal_tenant

    user, _ = await make_user("first-visit@test.dev")
    async with SessionLocal() as db_a:
        created, _ = await personal_tenant(db_a, await db_a.get(User, user.id))
        created_id = created.id
    async with SessionLocal() as db_b:
        user_b = await db_b.get(User, user.id)
        real_execute = db_b.execute
        calls = 0

        class Missed:
            @staticmethod
            def scalar_one_or_none():
                return None

        async def racing_execute(statement, *args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:  # B's first lookup ran before A committed
                return Missed()
            return await real_execute(statement, *args, **kwargs)

        db_b.execute = racing_execute
        tenant, role = await personal_tenant(db_b, user_b)
        assert (tenant.id, role) == (created_id, "owner")
    async with SessionLocal() as db:
        assert len((await db.execute(select(Tenant))).scalars().all()) == 1
