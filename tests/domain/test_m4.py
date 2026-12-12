"""M4 gate (server side of AT-09): gameplay layer, play gate, stable head
promotion and isolation from previews, play saves.

Real physics (no wall crossing, door, pickup, audio, inputs) is exercised in
the browser: e2e/tests/m4-play.spec.ts.
"""

import copy
import uuid

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.domain.worldfactory import journal
from app.domain.worldfactory.errors import WFError
from app.domain.worldfactory.generators import gameplay, greybox
from app.domain.worldfactory.generators.glb import glb_bounds, parse_glb
from app.domain.worldfactory.handlers import HANDLERS
from app.domain.worldfactory.models import Branch, Task
from app.domain.worldfactory.runs import claim_task, complete_task
from tests.domain.conftest import PROMPT_BODY, drain_worker, make_user
from tests.domain.test_m2 import base_url, built_world, edit_done, snapshot

pytestmark = pytest.mark.anyio


async def run_tasks(run_id: str) -> list[Task]:
    async with SessionLocal() as db:
        return list((await db.execute(select(Task).where(Task.run_id == run_id)
                                      .order_by(Task.position))).scalars().all())


def scene_bounds(scene: dict) -> dict:
    """Local AABB of every mesh asset, measured from the generators' bytes."""
    builders = {**{gameplay.ref(n.split("@")[0]): b for n, (b, _, _) in gameplay.ASSETS.items()}}
    bounds = {}
    for stage in greybox.STAGES.values():
        for spec in stage(42).assets:
            bounds[spec.asset_ref] = glb_bounds(spec.data)
    for ref, build in builders.items():
        bounds[ref] = glb_bounds(build())
    return {k: v for k, v in bounds.items() if k in scene["assets"]}


# ------------------------------------------------------------ generator/gate

def test_gameplay_assets_are_valid_and_deterministic():
    for ref, (build, _, _) in gameplay.ASSETS.items():
        data = build()
        parse_glb(data)
        assert build() == data, ref
    door = gameplay.gameplay_entities("ambience-fountain@1.0.0")[1]
    assert door["entity_id"] == "cafe-door"
    lo, hi = glb_bounds(gameplay.door_glb())
    # Hinge on the local origin, leaf along +Z: a +90° yaw swings it into the café.
    assert lo[2] >= 0 and hi[2] <= gameplay.DOOR_WIDTH and abs(lo[0]) < 0.1


async def test_create_run_ends_with_a_validated_stable_head(client):
    _, headers = await make_user("a@test.dev")
    ids = await built_world(client, headers)
    scene = await snapshot(client, headers, ids)
    assert scene["playable"] is True and scene["stable_revision_id"] == scene["revision_id"]
    by_id = {e["entity_id"]: e for e in scene["entities"]}
    for entity_id in ("cafe-pavilion", "cafe-door", "cafe-lantern", "square-fountain",
                      "spawn-point"):
        assert entity_id in by_id
    # Every mesh entity carries an explicit collision policy.
    for entity in scene["entities"]:
        assert entity["components"]["collision"]["shape"] in gameplay.SUPPORTED_SHAPES
    assert by_id["building-001"]["components"]["collision"]["shape"] == "box"
    assert by_id["roof-001"]["components"]["collision"]["shape"] == "mesh"
    assert by_id["cafe-door"]["components"]["collision"]["body"] == "kinematic"
    assert by_id["square-fountain"]["components"]["audio"]["asset_ref"] in scene["assets"]

    tasks = await run_tasks(ids["run_id"])
    gate = tasks[-1]
    assert gate.handler == "play.validate" and gate.status == "succeeded"
    assert gate.result["ok"] is True
    assert {c["name"] for c in gate.result["checks"]} == {
        "spawn_unique", "collision_declared", "interactions_valid", "spawn_in_bounds",
        "spawn_grounded", "spawn_clear"}
    assert gate.result["spawn"]["ground"] in ("road-main", "terrain")
    assert gate.result["stable_revision_id"] == scene["revision_id"]

    revisions = (await client.get(f"{base_url(ids)}/revisions", headers=headers)).json()
    head = revisions["items"][0]
    assert head["is_stable"] and head["status"] == "validated" and head["playable"]
    assert all(not r["is_stable"] for r in revisions["items"][1:])


def test_gate_rejects_a_spawn_inside_a_wall_and_bad_interactions():
    stages = [s(42) for s in greybox.STAGES.values()]
    scene = {"entities": [], "assets": {}}
    for stage in stages:
        for spec in stage.assets:
            scene["assets"][spec.asset_ref] = {"media_type": "model/gltf-binary"}
        for op in stage.operations:
            if op["op"] == "entity.upsert":
                scene["entities"] = [e for e in scene["entities"]
                                     if e["entity_id"] != op["entity"]["entity_id"]]
                scene["entities"].append(copy.deepcopy(op["entity"]))
    for ref in gameplay.ASSETS:
        scene["assets"][ref] = {"media_type": "model/gltf-binary"}
    scene["entities"] += gameplay.gameplay_entities("ambience-fountain@1.0.0")
    for entity in scene["entities"]:
        entity["components"].setdefault("collision", gameplay.collision_for(entity))
    bounds = scene_bounds(scene)
    assert gameplay.validate_scene(scene, bounds)["ok"] is True

    # Spawn moved into building-002 -> capsule blocked.
    bad = copy.deepcopy(scene)
    building = next(e for e in bad["entities"] if e["entity_id"] == "building-002")
    spawn = next(e for e in bad["entities"] if e["entity_id"] == "spawn-point")
    spawn["transform"]["position_m"] = list(building["transform"]["position_m"])
    report = gameplay.validate_scene(bad, bounds)
    failed = {c["name"] for c in report["checks"] if not c["ok"]}
    assert "spawn_clear" in failed and report["ok"] is False

    # Floating spawn, missing collision, solid pickup, door without kinematic body.
    bad = copy.deepcopy(scene)
    by_id = {e["entity_id"]: e for e in bad["entities"]}
    by_id["spawn-point"]["transform"]["position_m"][1] = 6.0
    del by_id["building-004"]["components"]["collision"]
    by_id["cafe-lantern"]["components"]["collision"] = {"shape": "box", "center": [0, 0, 0],
                                                        "size": [1, 1, 1]}
    by_id["cafe-door"]["components"]["collision"].pop("body")
    report = gameplay.validate_scene(bad, bounds)
    failed = {c["name"] for c in report["checks"] if not c["ok"]}
    assert failed == {"spawn_grounded", "collision_declared", "interactions_valid"}

    # Two spawns.
    bad = copy.deepcopy(scene)
    twin = copy.deepcopy(next(e for e in bad["entities"] if e["entity_id"] == "spawn-point"))
    twin["entity_id"] = "spawn-2"
    bad["entities"].append(twin)
    assert {c["name"] for c in gameplay.validate_scene(bad, bounds)["checks"]
            if not c["ok"]} == {"spawn_unique"}


# ------------------------------------------------------------- stable isolation

async def test_edit_on_playable_world_moves_stable_through_the_gate(client):
    _, headers = await make_user("a@test.dev")
    ids = await built_world(client, headers)
    before = await snapshot(client, headers, ids)
    await edit_done(client, headers, ids, "building-002", "enduit bleu")
    after = await snapshot(client, headers, ids)
    assert after["revision_id"] != before["revision_id"]
    assert after["stable_revision_id"] == after["revision_id"]
    run_id = (await client.get(f"/api/wf/v1/worlds/{ids['world_id']}",
                               headers=headers)).json()["branch"]["last_run_id"]
    assert [t.handler for t in await run_tasks(run_id)] == ["edit.apply", "play.validate"]


async def test_rollback_keeps_stable_until_made_playable_again(client):
    _, headers = await make_user("a@test.dev")
    ids = await built_world(client, headers)
    live = await snapshot(client, headers, ids)
    revisions = (await client.get(f"{base_url(ids)}/revisions", headers=headers)).json()
    greybox_only = next(r for r in revisions["items"] if r["ordinal"] == 4)
    response = await client.post(f"{base_url(ids)}/rollback",
                                 json={"base_revision": live["revision_id"],
                                       "target_revision": greybox_only["revision_id"]},
                                 headers={**headers, "Idempotency-Key": "rb"})
    assert response.status_code == 201, response.text
    restored = await snapshot(client, headers, ids)
    # Preview moved back (no café), the stable head did NOT follow.
    assert restored["playable"] is False
    assert restored["stable_revision_id"] == live["revision_id"]
    assert not any(e["entity_id"] == "cafe-door" for e in restored["entities"])
    stable = await snapshot(client, headers, ids, revision=restored["stable_revision_id"])
    assert any(e["entity_id"] == "cafe-door" for e in stable["entities"])

    playable = await client.post(f"{base_url(ids)}/playable",
                                 headers={**headers, "Idempotency-Key": "p1"})
    assert playable.status_code == 202, playable.text
    busy = await client.post(f"{base_url(ids)}/playable",
                             headers={**headers, "Idempotency-Key": "p2"})
    assert busy.status_code == 409 and busy.json()["code"] == "branch_busy"
    await drain_worker()
    run = (await client.get(playable.json()["urls"]["run"], headers=headers)).json()
    assert run["status"] == "succeeded", run
    again = await snapshot(client, headers, ids)
    assert again["playable"] and again["stable_revision_id"] == again["revision_id"]
    assert {e["entity_id"] for e in again["entities"]} == {e["entity_id"]
                                                          for e in live["entities"]}


async def test_playable_run_is_idempotent_on_an_already_playable_head(client):
    _, headers = await make_user("a@test.dev")
    ids = await built_world(client, headers)
    before = await snapshot(client, headers, ids)
    response = await client.post(f"{base_url(ids)}/playable",
                                 headers={**headers, "Idempotency-Key": "p"})
    await drain_worker()
    tasks = await run_tasks(response.json()["run_id"])
    assert [t.status for t in tasks] == ["succeeded", "succeeded"]
    assert tasks[0].result["unchanged"] is True and tasks[1].result["already_stable"] is True
    after = await snapshot(client, headers, ids)
    assert after["revision_id"] == before["revision_id"]  # no empty revision


async def test_promotion_is_refused_if_the_work_head_moved(client):
    """CAS: the gate validated revision R; a commit landed meanwhile -> no promotion."""
    _, headers = await make_user("a@test.dev")
    ids = await built_world(client, headers)
    stable_before = (await snapshot(client, headers, ids))["stable_revision_id"]

    async def direct_commit(sky: str) -> None:
        async with SessionLocal() as db:
            branch = (await db.execute(select(Branch).where(
                Branch.id == ids["branch_id"]))).scalar_one()
            branch = await journal.lock_branch(db, branch.id, branch.tenant_id)
            await journal.commit_revision(
                db, branch, base_revision=branch.work_head,
                operations=[{"op": "environment.set", "environment": {"sky": sky}}],
                reason=f"ciel {sky}", playable=True)
            await db.commit()

    await direct_commit("cloudy")  # playable preview, not yet validated
    response = await client.post(f"{base_url(ids)}/playable",
                                 headers={**headers, "Idempotency-Key": "p"})
    assert response.status_code == 202
    ctx = await claim_task(SessionLocal)
    await complete_task(SessionLocal, ctx, await HANDLERS[ctx.handler](SessionLocal, ctx))
    ctx = await claim_task(SessionLocal)
    assert ctx.handler == "play.validate"
    outcome = await HANDLERS[ctx.handler](SessionLocal, ctx)
    assert outcome.promote is True
    await direct_commit("overcast")  # a concurrent commit moves the work head
    with pytest.raises(WFError) as exc:
        await complete_task(SessionLocal, ctx, outcome)
    assert exc.value.code == "stale_base"
    after = await snapshot(client, headers, ids)
    assert after["stable_revision_id"] == stable_before != after["revision_id"]


# ------------------------------------------------------------------- saves

def save_body(revision_id: str, **state) -> dict:
    return {"revision_id": revision_id, "schema_version": 1, "state": {
        "player": {"position_m": [1.0, 0.1, 30.0], "yaw_deg": 45.0, "pitch_deg": -5.0},
        "entities": {"cafe-door": {"open": True}, "cafe-lantern": {"taken": True}},
        "inventory": ["lanterne"], "play_time_s": 12.5, **state}}


async def test_play_save_roundtrip_validation_and_isolation(client):
    _, headers = await make_user("a@test.dev")
    _, other = await make_user("b@test.dev")
    ids = await built_world(client, headers)
    scene = await snapshot(client, headers, ids)
    url = f"{base_url(ids)}/play-save"
    assert (await client.get(url, headers=headers)).status_code == 404

    ok = await client.put(url, json=save_body(scene["stable_revision_id"]), headers=headers)
    assert ok.status_code == 200, ok.text
    saved = (await client.get(url, headers=headers)).json()
    assert saved["state"]["inventory"] == ["lanterne"]
    assert saved["revision_id"] == saved["stable_revision_id"] == scene["stable_revision_id"]

    overwrite = save_body(scene["stable_revision_id"], inventory=[])
    assert (await client.put(url, json=overwrite, headers=headers)).status_code == 200
    assert (await client.get(url, headers=headers)).json()["state"]["inventory"] == []

    cases = [
        (save_body(scene["stable_revision_id"], secret="x"), 422),
        ({**save_body(scene["stable_revision_id"]), "extra": 1}, 422),
        (save_body(scene["stable_revision_id"], entities={"cafe-door": {"open": "yes"}}), 422),
        (save_body(scene["stable_revision_id"],
                   player={"position_m": [1, 2], "yaw_deg": 0}), 422),
        (save_body(scene["stable_revision_id"], inventory=["x" * 100] * 200), 413),
        ({**save_body(scene["stable_revision_id"]), "schema_version": 2}, 422),
        (save_body(str(uuid.uuid4())), 404),
    ]
    for body, status in cases:
        response = await client.put(url, json=body, headers=headers)
        assert response.status_code == status, (body, response.text)

    # A preview (non validated) revision cannot carry a save.
    revisions = (await client.get(f"{base_url(ids)}/revisions", headers=headers)).json()
    preview = next(r for r in revisions["items"] if r["status"] != "validated")
    response = await client.put(url, json=save_body(preview["revision_id"]), headers=headers)
    assert response.status_code == 422 and response.json()["code"] == "not_stable"

    # Another tenant sees nothing, cannot write.
    assert (await client.get(url, headers=other)).status_code == 404
    assert (await client.put(url, json=save_body(scene["stable_revision_id"]),
                             headers=other)).status_code == 404


async def test_playable_world_from_prompt_body_is_deterministic(client):
    _, headers = await make_user("a@test.dev")
    a = await built_world(client, headers, seed=PROMPT_BODY.get("seed", 42))
    b = await built_world(client, headers, seed=PROMPT_BODY.get("seed", 42))
    sa, sb = await snapshot(client, headers, a), await snapshot(client, headers, b)
    assert sa["entities"] == sb["entities"] and sa["assets"] == sb["assets"]
    async with SessionLocal() as db:
        branches = (await db.execute(select(Branch))).scalars().all()
    assert all(b.stable_head == b.work_head for b in branches)
