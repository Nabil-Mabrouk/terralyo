"""World Factory API end to end (ASGI): create → worker → revisions → snapshot.

Covers AT-01 (fixture run with real commits), AT-03/AT-08 (atomic commits,
idempotency, stale fence), AT-06/AT-12 (blob ACL, tenant isolation), AT-11
(zero external cost, LOCAL_ONLY only).
"""

import json
import os
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, update

from app.core.database import SessionLocal
from app.core.models import UserRole
from app.domain.worldfactory import protocol
from app.domain.worldfactory.journal import event_wire
from app.domain.worldfactory.models import Event, Task, utcnow
from app.domain.worldfactory.runs import claim_task, complete_task, supervise, TaskOutcome
from tests.domain.conftest import IS_POSTGRES, PROMPT_BODY, drain_worker, make_user

pytestmark = pytest.mark.anyio


async def create(client, headers, key="k1", body=None):
    return await client.post("/api/wf/v1/worlds", json=body or PROMPT_BODY,
                             headers={**headers, "Idempotency-Key": key})


async def all_events(branch_id: str) -> list[dict]:
    async with SessionLocal() as db:
        rows = (await db.execute(select(Event).where(Event.branch_id == branch_id)
                                 .order_by(Event.seq))).scalars().all()
    return [event_wire(e) for e in rows]


async def test_health_needs_no_auth(client):
    response = await client.get("/api/wf/v1/health")
    assert response.status_code == 200
    assert response.json()["external_models"] == "disabled"


async def test_full_live_build_run(client):
    _, headers = await make_user("a@test.dev")
    response = await create(client, headers)
    assert response.status_code == 202, response.text
    ids = response.json()
    world, branch, run = ids["world_id"], ids["branch_id"], ids["run_id"]

    # Root snapshot before any work: empty, watermark covers run.started/plan.
    root = (await client.get(ids["urls"]["snapshot"], headers=headers)).json()
    assert root["entities"] == [] and root["event_watermark"] == 2

    assert await drain_worker() == 6  # 4 greybox stages + gameplay setup + play gate
    run_state = (await client.get(f"/api/wf/v1/runs/{run}", headers=headers)).json()
    assert run_state["status"] == "succeeded"
    assert run_state["progress"]["ratio"] == 1.0
    world_state = (await client.get(f"/api/wf/v1/worlds/{world}", headers=headers)).json()
    assert world_state["branch"]["active_run_id"] is None
    assert world_state["branch"]["last_run_id"] == run

    events = await all_events(branch)
    assert [e["sequence"] for e in events] == list(range(1, len(events) + 1))
    for event in events:
        protocol.validate("event", event)
    commits = [e for e in events if e["type"] == "revision.committed"]
    assert len(commits) == 5
    assert events[-1]["type"] == "run.completed"
    assert events[-1]["payload"]["external_cost"]["computed"] == "0"

    # Snapshot == replay(root snapshot, events after its watermark).
    live = (await client.get(ids["urls"]["snapshot"], headers=headers)).json()
    replayed = protocol.replay(root, [e for e in events if e["sequence"] > 2])
    key = lambda s: sorted(s["entities"], key=lambda e: e["entity_id"])  # noqa: E731
    assert key(replayed) == key(live)
    assert replayed["assets"] == live["assets"]
    assert replayed["revision_id"] == live["revision_id"]
    assert len(live["entities"]) == 2 + 5 + 5 + 5
    # The play gate promoted the last work head (M4).
    assert live["playable"] is True and live["stable_revision_id"] == live["revision_id"]
    stable = [e for e in events if e["type"] == "revision.stable"]
    assert [e["payload"]["revision_id"] for e in stable] == [live["revision_id"]]

    # The facade variant changed one entity; the four others are untouched.
    last_ops = commits[-2]["payload"]["operations"]
    assert [op["entity"]["entity_id"] for op in last_ops if op["op"] == "entity.upsert"] == [
        "building-003"]

    # Historical snapshot of revision 2 (volumes, no roofs).
    revisions = (await client.get(
        f"/api/wf/v1/worlds/{world}/branches/{branch}/revisions", headers=headers)).json()
    assert [r["ordinal"] for r in revisions["items"]] == [5, 4, 3, 2, 1, 0]
    second = next(r for r in revisions["items"] if r["ordinal"] == 2)
    old = (await client.get(ids["urls"]["snapshot"], params={"revision": second["revision_id"]},
                            headers=headers)).json()
    assert len(old["entities"]) == 7
    assert not any(e["entity_id"].startswith("roof") for e in old["entities"])

    # Every bound blob is downloadable, correct bytes, immutable caching.
    for asset in live["assets"].values():
        blob = await client.get(f"/api/wf/v1/blobs/{asset['sha256']}", headers=headers)
        assert blob.status_code == 200
        assert len(blob.content) == asset["size_bytes"]
        assert blob.headers["content-type"] == asset["media_type"]
        assert "immutable" in blob.headers["cache-control"]


async def test_idempotency(client):
    _, headers = await make_user("a@test.dev")
    first = await create(client, headers, key="same")
    again = await create(client, headers, key="same")
    assert again.status_code == 202 and again.json() == first.json()
    other = await create(client, headers, key="same", body={**PROMPT_BODY, "seed": 7})
    assert other.status_code == 409 and other.json()["code"] == "idempotency_key_reused"
    missing = await client.post("/api/wf/v1/worlds", json=PROMPT_BODY, headers=headers)
    assert missing.status_code == 400
    worlds = (await client.get("/api/wf/v1/worlds", headers=headers)).json()["items"]
    assert len(worlds) == 1


async def test_validation_and_budget_policy(client):
    _, headers = await make_user("a@test.dev")
    bad = await create(client, headers, key="a", body={"mode": "prompt", "budget": {}})
    assert bad.status_code == 422 and bad.json()["code"] == "validation_error"
    online = {**PROMPT_BODY, "budget": {"mode": "ONLINE_CAPPED", "currency": "USD",
                                        "maximum": "5"}}
    refused = await create(client, headers, key="b", body=online)
    assert refused.status_code == 422 and refused.json()["code"] == "budget_mode_unavailable"
    assert set(refused.json()) == {"code", "message", "details", "request_id"}


async def test_tenant_isolation(client):
    _, a = await make_user("a@test.dev")
    _, b = await make_user("b@test.dev")
    ids = (await create(client, a)).json()
    await drain_worker()
    snap = (await client.get(ids["urls"]["snapshot"], headers=a)).json()
    sha = next(iter(snap["assets"].values()))["sha256"]
    for url in (f"/api/wf/v1/worlds/{ids['world_id']}", ids["urls"]["snapshot"],
                ids["urls"]["run"], f"/api/wf/v1/blobs/{sha}",
                f"/api/wf/v1/worlds/{ids['world_id']}/branches/{ids['branch_id']}/revisions"):
        response = await client.get(url, headers=b)
        assert response.status_code == 404, url
    assert (await client.get("/api/wf/v1/worlds", headers=b)).json()["items"] == []
    cmd = await client.post(f"{ids['urls']['run']}/commands", json={"command": "cancel"},
                            headers=b)
    assert cmd.status_code == 404
    # Same blob content created by B's own world: B gets access through its own ref only.
    ids_b = (await create(client, b, key="kb")).json()
    await drain_worker()
    assert (await client.get(f"/api/wf/v1/blobs/{sha}", headers=b)).status_code == 200
    assert ids_b["world_id"] != ids["world_id"]


async def test_auth_and_role_gate(client):
    assert (await client.get("/api/wf/v1/worlds")).status_code == 401
    _, plain = await make_user("u@test.dev", role=UserRole.user)
    response = await client.get("/api/wf/v1/worlds", headers=plain)
    assert response.status_code == 403  # WF_MIN_ROLE=admin until M9


async def test_pause_resume_cancel(client):
    _, headers = await make_user("a@test.dev")
    ids = (await create(client, headers)).json()
    run_url = ids["urls"]["run"]
    paused = (await client.post(f"{run_url}/commands", json={"command": "pause"},
                                headers=headers)).json()
    assert paused["status"] == "paused"
    assert await drain_worker() == 0  # nothing claimed while paused
    resumed = (await client.post(f"{run_url}/commands", json={"command": "resume"},
                                 headers=headers)).json()
    assert resumed["status"] == "queued"
    ctx = await claim_task(SessionLocal)  # one task in flight
    assert ctx is not None
    cancelling = (await client.post(f"{run_url}/commands", json={"command": "cancel"},
                                    headers=headers)).json()
    assert cancelling["status"] == "cancelling"
    from app.domain.worldfactory.handlers import HANDLERS
    outcome = await HANDLERS[ctx.handler](SessionLocal, ctx)
    await complete_task(SessionLocal, ctx, outcome)  # in-flight work still commits atomically
    await supervise(SessionLocal)
    final = (await client.get(run_url, headers=headers)).json()
    assert final["status"] == "cancelled"
    assert [t["status"] for t in final["tasks"]] == ["succeeded"] + ["cancelled"] * 5
    again = await client.post(f"{run_url}/commands", json={"command": "resume"}, headers=headers)
    assert again.status_code == 409 and again.json()["code"] == "run_terminal"


async def test_stale_fence_is_rejected_and_lease_recovered(client):
    _, headers = await make_user("a@test.dev")
    ids = (await create(client, headers)).json()
    ctx = await claim_task(SessionLocal, worker_id="worker-a")
    # Lease expires: the supervisor requeues the task for another worker.
    async with SessionLocal() as db:
        await db.execute(update(Task).where(Task.id == ctx.task_id)
                         .values(lease_expires_at=utcnow() - timedelta(seconds=1)))
        await db.commit()
    await supervise(SessionLocal)
    ctx_b = await claim_task(SessionLocal, worker_id="worker-b")
    assert ctx_b.task_id == ctx.task_id and ctx_b.fence == ctx.fence + 1
    from app.domain.worldfactory.errors import WFError
    with pytest.raises(WFError) as exc:
        await complete_task(SessionLocal, ctx, TaskOutcome(), worker_id="worker-a")
    assert exc.value.code == "stale_lease"
    events = await all_events(ids["branch_id"])
    assert [e["type"] for e in events].count("task.failed") == 1  # lease expiry reported
    assert not any(e["type"] == "revision.committed" for e in events)


@pytest.mark.skipif(not IS_POSTGRES, reason="row locks (SKIP LOCKED) need PostgreSQL")
async def test_concurrent_claims_never_share_a_task(client):
    import asyncio
    _, a = await make_user("a@test.dev")
    _, b = await make_user("b@test.dev")
    await create(client, a)
    await create(client, b, key="kb")
    results = await asyncio.gather(*(claim_task(SessionLocal, worker_id=f"w{i}")
                                     for i in range(6)))
    claimed = [r.task_id for r in results if r is not None]
    # Two runs, each with exactly one claimable task (linear dependencies).
    assert len(claimed) == len(set(claimed)) == 2


FIXTURE = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "domain" / "worldfactory"
           / "protocol" / "fixtures" / "greybox-run.json")


async def test_cross_language_fixture(client):
    """A real server run is the shared fixture for the Python and TS reducers.

    WF_WRITE_FIXTURES=1 regenerates it; otherwise the committed file must
    still replay to its recorded final state with the Python reducer.
    """
    if os.environ.get("WF_WRITE_FIXTURES") == "1":
        _, headers = await make_user("fixture@test.dev")
        ids = (await create(client, headers, key="fixture")).json()
        root = (await client.get(ids["urls"]["snapshot"], headers=headers)).json()
        await drain_worker()
        final = (await client.get(ids["urls"]["snapshot"], headers=headers)).json()
        events = [e for e in await all_events(ids["branch_id"])
                  if e["sequence"] > root["event_watermark"]]
        FIXTURE.write_text(json.dumps({"root": root, "events": events, "final": final},
                                      indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    replayed = protocol.replay(data["root"], data["events"])
    assert replayed == data["final"]
