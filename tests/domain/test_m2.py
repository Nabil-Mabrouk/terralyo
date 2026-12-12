"""M2 gate: catalogue reuse/dedup/immutability, local patches with impact,
concurrency, rollback and fork (AT-06, AT-07, AT-08, AT-12 tenant isolation)."""

import uuid

import pytest
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.domain.worldfactory import catalogue, impact, journal, protocol
from app.domain.worldfactory.edits import parse_intent
from app.domain.worldfactory.errors import WFError
from app.domain.worldfactory.generators import greybox
from app.domain.worldfactory.generators.glb import parse_glb
from app.domain.worldfactory.models import Blob, BlobRef, Branch, Task
from tests.domain.conftest import PROMPT_BODY, drain_worker, make_user

pytestmark = pytest.mark.anyio
BUDGET = {"mode": "LOCAL_ONLY", "currency": "USD", "maximum": "0"}


async def built_world(client, headers, seed=42) -> dict:
    response = await client.post("/api/wf/v1/worlds", json={**PROMPT_BODY, "seed": seed},
                                 headers={**headers, "Idempotency-Key": str(uuid.uuid4())})
    assert response.status_code == 202, response.text
    await drain_worker()
    return response.json()


def base_url(ids: dict) -> str:
    return f"/api/wf/v1/worlds/{ids['world_id']}/branches/{ids['branch_id']}"


async def snapshot(client, headers, ids, revision=None) -> dict:
    params = {"revision": revision} if revision else None
    response = await client.get(f"{base_url(ids)}/snapshot", headers=headers, params=params)
    assert response.status_code == 200, response.text
    return response.json()


async def edit(client, headers, ids, entity_id, prompt, *, base=None, key=None, scope="instance"):
    base = base or (await snapshot(client, headers, ids))["revision_id"]
    return await client.post(
        f"{base_url(ids)}/edits",
        json={"base_revision": base, "entity_id": entity_id, "prompt": prompt,
              "scope": scope, "budget": BUDGET},
        headers={**headers, "Idempotency-Key": key or str(uuid.uuid4())})


async def edit_done(client, headers, ids, entity_id, prompt) -> dict:
    response = await edit(client, headers, ids, entity_id, prompt)
    assert response.status_code == 202, response.text
    await drain_worker()
    run = (await client.get(f"/api/wf/v1/runs/{response.json()['run_id']}",
                            headers=headers)).json()
    assert run["status"] == "succeeded", run
    async with SessionLocal() as db:
        task = (await db.execute(select(Task).where(Task.run_id == run["run_id"],
                                                    Task.handler == "edit.apply"))).scalar_one()
    return task.result


async def blob_count() -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(Blob))).scalar_one()


async def task_results(run_id: str) -> list[dict]:
    async with SessionLocal() as db:
        rows = (await db.execute(select(Task).where(Task.run_id == run_id)
                                 .order_by(Task.position))).scalars().all()
    return [t.result for t in rows]


# ------------------------------------------------------------------ AT-06 reuse

async def test_second_world_reuses_catalogue_and_blobs(client):
    _, headers = await make_user("a@test.dev")
    first = await built_world(client, headers, seed=42)
    # Asset-producing tasks: 4 greybox stages + gameplay setup (the gate has none).
    first_results = [r for r in await task_results(first["run_id"]) if "catalogue" in r]
    assert len(first_results) == 5
    assert all(r["catalogue"]["reused"] == [] for r in first_results)
    blobs_after_first = await blob_count()
    assert blobs_after_first == 11  # one blob per distinct asset version (5 + 5 gameplay + 1 wav)

    second = await built_world(client, headers, seed=7)
    results = [r for r in await task_results(second["run_id"]) if "catalogue" in r]
    assert all(r["catalogue"]["created"] == [] for r in results)  # nothing rebuilt
    assert sum(len(r["catalogue"]["reused"]) for r in results) == 11
    assert await blob_count() == blobs_after_first  # dedup: no new bytes

    a, b = await snapshot(client, headers, first), await snapshot(client, headers, second)
    assert a["assets"] == b["assets"]  # same pinned blobs...
    assert a["entities"] != b["entities"]  # ...different worlds (other seed)
    async with SessionLocal() as db:
        refs = (await db.execute(select(BlobRef.world_id, func.count())
                                 .group_by(BlobRef.world_id))).all()
    assert sorted(n for _, n in refs) == [11, 11]  # one ACL reference per world

    listing = (await client.get("/api/wf/v1/assets", headers=headers)).json()
    usage = {i["asset_ref"]: i["usage"] for i in listing["items"]}
    assert usage["building-volume@1.0.0"] == {"worlds": 2, "instances": 8}  # 4 grey + 4 grey
    assert usage["roof-gable@1.0.0"] == {"worlds": 2, "instances": 10}
    found = (await client.get("/api/wf/v1/assets", headers=headers,
                              params={"query": "roof"})).json()["items"]
    assert [i["asset_ref"] for i in found] == ["roof-gable@1.0.0"]
    detail = (await client.get("/api/wf/v1/assets/roof-gable/versions/1.0.0",
                               headers=headers)).json()
    assert detail["manifest"]["bounds_m"] == [[-0.5, 0.0, -0.5], [0.5, 1.0, 0.5]]
    assert detail["manifest"]["license"]["verified"] is True


async def test_published_versions_are_immutable_and_not_propagated(client):
    user, headers = await make_user("a@test.dev")
    ids = await built_world(client, headers)
    before = await snapshot(client, headers, ids)
    tenant_id = (await client.get("/api/wf/v1/me", headers=headers)).json()["tenant_id"]
    spec = greybox.stage_volumes(42).assets[0]

    async with SessionLocal() as db:
        same = await catalogue.publish(
            db, tenant_id, asset_ref="probe@1.0.0", data=spec.data, media_type=spec.media_type,
            category="test", tags=[], manifest={})
        again = await catalogue.publish(
            db, tenant_id, asset_ref="probe@1.0.0", data=spec.data, media_type=spec.media_type,
            category="test", tags=[], manifest={})
        assert again.id == same.id  # idempotent publication
        other = greybox.stage_facade_variant(42).assets[0].data
        with pytest.raises(WFError) as exc:
            await catalogue.publish(db, tenant_id, asset_ref="probe@1.0.0", data=other,
                                    media_type=spec.media_type, category="test", tags=[],
                                    manifest={})
        assert exc.value.code == "version_immutable"
        # Generator inputs changed without a version bump: refused, not rebuilt.
        with pytest.raises(WFError) as exc:
            await catalogue.ensure_generated(
                db, tenant_id, asset_ref=spec.asset_ref, build=spec.build, validate=parse_glb,
                media_type=spec.media_type, category=spec.category, tags=[],
                cache_inputs={**spec.cache_inputs, "params": {"changed": True}})
        assert exc.value.code == "version_immutable"
        # A new version is a new row; the existing world stays pinned to 1.0.0.
        await catalogue.publish(db, tenant_id, asset_ref="building-volume@1.1.0", data=other,
                                media_type=spec.media_type, category="architecture/volume",
                                tags=[], manifest={})

    after = await snapshot(client, headers, ids)
    assert after == before
    lock = (await client.get(f"{base_url(ids)}/revisions/{after['revision_id']}/lock",
                             headers=headers)).json()
    pinned = lock["references"]["building-volume@1.0.0"]
    assert pinned["sha256"] == before["assets"]["building-volume@1.0.0"]["sha256"]
    assert len(pinned["manifest_sha256"]) == 64
    assert "building-volume@1.1.0" not in lock["references"]


# ------------------------------------------------------------- AT-07 patches

async def test_material_edit_is_local_and_keeps_derived_hashes(client):
    _, headers = await make_user("a@test.dev")
    ids = await built_world(client, headers)
    other = await built_world(client, headers, seed=7)
    other_before = await snapshot(client, headers, other)
    before = await snapshot(client, headers, ids)
    blobs = await blob_count()

    result = await edit_done(client, headers, ids, "building-002", "Enduit bleu, s'il te plaît")
    after = await snapshot(client, headers, ids)
    report = result["impact"]
    assert report["fields"] == ["material"]
    assert report["changed"] == ["materials"]
    assert set(report["unchanged"]) == {"mesh", "collision", "nav", "audio"}
    assert report["rebuild"] == ["local_material", "preview"]
    assert report["other_entities_unchanged"] is True
    assert result["blender_invocations"] == 0 and result["external_cost"] == "0"

    old = {e["entity_id"]: e for e in before["entities"]}
    new = {e["entity_id"]: e for e in after["entities"]}
    assert {e for e in new if new[e] != old[e]} == {"building-002"}
    assert new["building-002"]["overrides"]["material"]["base_color"] == [0.36, 0.52, 0.72, 1.0]
    assert new["building-002"]["asset_ref"] == old["building-002"]["asset_ref"]  # same mesh
    assert after["assets"] == before["assets"] and await blob_count() == blobs
    assert await snapshot(client, headers, other) == other_before  # other world intact

    revisions = (await client.get(f"{base_url(ids)}/revisions", headers=headers)).json()
    head = revisions["items"][0]
    assert head["operation_count"] == 1 and head["reason"].startswith("Retouche de Bâtiment 002")


async def test_audio_edit_generates_wav_without_geometry_and_is_reused(client):
    _, headers = await make_user("a@test.dev")
    ids = await built_world(client, headers)
    result = await edit_done(client, headers, ids, "building-001", "Ajoute un son de vagues")
    assert result["impact"]["changed"] == ["audio"]
    assert set(result["impact"]["unchanged"]) == {"mesh", "collision", "nav", "materials"}
    assert result["catalogue"]["created"] == ["ambience-waves@1.0.0"]
    assert result["blender_invocations"] == 0

    scene = await snapshot(client, headers, ids)
    sound = next(e for e in scene["entities"]
                 if e["entity_id"] == "building-001")["components"]["audio"]
    assert sound["asset_ref"] == "ambience-waves@1.0.0" and sound["loop"] is True
    asset = scene["assets"]["ambience-waves@1.0.0"]
    blob = await client.get(f"/api/wf/v1/blobs/{asset['sha256']}", headers=headers)
    assert blob.status_code == 200 and blob.headers["content-type"] == "audio/wav"
    assert blob.content[:4] == b"RIFF"

    second = await edit_done(client, headers, ids, "building-004", "un bruit de vagues ici")
    assert second["catalogue"] == {"reused": ["ambience-waves@1.0.0"], "created": []}
    louder = await edit_done(client, headers, ids, "building-001", "plus fort")
    assert louder["impact"]["changed"] == ["audio"]
    scene = await snapshot(client, headers, ids)
    gain = next(e for e in scene["entities"]
                if e["entity_id"] == "building-001")["components"]["audio"]["gain"]
    assert gain == 1.2


async def test_geometry_edit_invalidates_collision_not_nav(client):
    _, headers = await make_user("a@test.dev")
    ids = await built_world(client, headers)
    before = {e["entity_id"]: e for e in (await snapshot(client, headers, ids))["entities"]}
    result = await edit_done(client, headers, ids, "building-001", "ajoute un étage")
    report = result["impact"]
    assert report["fields"] == ["geometry"]
    assert set(report["changed"]) == {"mesh", "collision"}
    assert set(report["unchanged"]) == {"nav", "materials", "audio"}  # footprint kept
    assert "collision" in report["rebuild"] and "nav" not in report["rebuild"]
    assert report["spatial"]["children"] == ["roof-001"]
    assert report["entities"] == ["building-001", "roof-001"]

    after = {e["entity_id"]: e for e in (await snapshot(client, headers, ids))["entities"]}
    old_h = before["building-001"]["components"]["dimensions_m"][1]
    assert after["building-001"]["components"]["dimensions_m"][1] == round(old_h + 3.0, 2)
    roof_h = after["roof-001"]["components"]["roof"]["height_m"]
    world_roof = after["roof-001"]["transform"]["scale"][1] * (old_h + 3.0)
    assert abs(world_roof - roof_h) < 0.01  # the roof keeps its real height
    assert {e for e in after if after[e] != before[e]} == {"building-001", "roof-001"}


async def test_edit_requests_are_validated(client):
    _, headers = await make_user("a@test.dev")
    ids = await built_world(client, headers)
    response = await edit(client, headers, ids, "building-001", "fais quelque chose de beau")
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "intent_not_understood" and body["details"]["supported"]
    response = await edit(client, headers, ids, "terrain", "ajoute un étage")
    assert response.json()["code"] == "intent_not_applicable"
    response = await edit(client, headers, ids, "building-001", "enduit bleu", scope="library")
    assert response.json()["code"] == "scope_not_available"
    response = await edit(client, headers, ids, "nope", "enduit bleu")
    assert response.status_code == 404 and response.json()["code"] == "entity_not_found"
    response = await edit(client, headers, ids, "building-001", "ajoute un son")
    assert response.json()["code"] == "intent_ambiguous"


# ----------------------------------------------------------- AT-08 concurrency

async def test_stale_base_busy_branch_and_idempotency(client):
    _, headers = await make_user("a@test.dev")
    created = await client.post("/api/wf/v1/worlds", json=PROMPT_BODY,
                                headers={**headers, "Idempotency-Key": "w"})
    ids = created.json()
    head = (await snapshot(client, headers, ids))["revision_id"]
    busy = await edit(client, headers, ids, "terrain", "vert", base=head)
    assert busy.status_code == 409 and busy.json()["code"] == "branch_busy"
    await drain_worker()

    stale = await edit(client, headers, ids, "building-001", "enduit bleu", base=head)
    assert stale.status_code == 409 and stale.json()["code"] == "stale_base"

    first = await edit(client, headers, ids, "building-001", "enduit bleu", key="same")
    replay = await edit(client, headers, ids, "building-001", "enduit bleu", key="same")
    assert replay.status_code == 202 and replay.json() == first.json()
    reused = await edit(client, headers, ids, "building-001", "enduit rose", key="same")
    assert reused.status_code == 409 and reused.json()["code"] == "idempotency_key_reused"


async def test_concurrent_commit_makes_the_edit_fail_without_overwrite(client):
    _, headers = await make_user("a@test.dev")
    ids = await built_world(client, headers)
    response = await edit(client, headers, ids, "building-001", "enduit bleu")
    run_id = response.json()["run_id"]
    # Another writer commits on the branch between planning and execution.
    async with SessionLocal() as db:
        branch = await db.get(Branch, ids["branch_id"])
        branch = await journal.lock_branch(db, branch.id, branch.tenant_id)
        await journal.commit_revision(
            db, branch, base_revision=branch.work_head, reason="concurrent", playable=False,
            operations=[{"op": "environment.set", "environment": {"sky": "overcast"}}])
        await db.commit()
        concurrent_head = branch.work_head
    await drain_worker()
    run = (await client.get(f"/api/wf/v1/runs/{run_id}", headers=headers)).json()
    assert run["status"] == "failed" and run["error"].startswith("stale_base")
    scene = await snapshot(client, headers, ids)
    assert scene["revision_id"] == concurrent_head  # nothing overwritten
    entity = next(e for e in scene["entities"] if e["entity_id"] == "building-001")
    assert entity["overrides"] == {}


# --------------------------------------------------------- rollback and fork

async def test_rollback_is_a_new_commit_with_the_target_content(client):
    _, headers = await make_user("a@test.dev")
    ids = await built_world(client, headers)
    target = await snapshot(client, headers, ids)
    await edit_done(client, headers, ids, "building-002", "enduit rose")
    await edit_done(client, headers, ids, "building-001", "ajoute un son de cloche")
    head = await snapshot(client, headers, ids)

    stale = await client.post(f"{base_url(ids)}/rollback",
                              json={"base_revision": target["revision_id"],
                                    "target_revision": target["revision_id"]},
                              headers={**headers, "Idempotency-Key": "r0"})
    assert stale.status_code == 409 and stale.json()["code"] == "stale_base"

    response = await client.post(f"{base_url(ids)}/rollback",
                                 json={"base_revision": head["revision_id"],
                                       "target_revision": target["revision_id"]},
                                 headers={**headers, "Idempotency-Key": "r1"})
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["content_hash"] == body["target_content_hash"]
    restored = await snapshot(client, headers, ids)
    assert restored["revision_id"] == body["revision_id"] != target["revision_id"]
    assert restored["entities"] == target["entities"]
    # Pinned refs stay bound (immutable, append-only) but are unused.
    assert "ambience-bell@1.0.0" in restored["assets"]
    revisions = (await client.get(f"{base_url(ids)}/revisions", headers=headers)).json()
    assert [r["ordinal"] for r in revisions["items"]][:3] == [8, 7, 6]  # history kept
    assert revisions["items"][0]["content_hash"] == revisions["items"][3]["content_hash"]


async def test_fork_copies_a_revision_into_a_new_world(client):
    _, headers = await make_user("a@test.dev")
    _, other_headers = await make_user("b@test.dev")
    ids = await built_world(client, headers)
    revisions = (await client.get(f"{base_url(ids)}/revisions", headers=headers)).json()
    second = next(r for r in revisions["items"] if r["ordinal"] == 2)

    denied = await client.post(f"{base_url(ids)}/fork",
                               json={"revision_id": second["revision_id"], "name": "x"},
                               headers={**other_headers, "Idempotency-Key": "f"})
    assert denied.status_code == 404
    response = await client.post(f"{base_url(ids)}/fork",
                                 json={"revision_id": second["revision_id"],
                                       "name": "Variante"},
                                 headers={**headers, "Idempotency-Key": "f"})
    assert response.status_code == 201, response.text
    fork = response.json()
    fork_ids = {"world_id": fork["world_id"], "branch_id": fork["branch"]["branch_id"]}
    copied = await snapshot(client, headers, fork_ids)
    original = await snapshot(client, headers, ids, revision=second["revision_id"])
    assert copied["entities"] == original["entities"] and copied["assets"] == original["assets"]
    assert fork["input_mode"] == "fork"
    # The fork evolves independently.
    await edit_done(client, headers, fork_ids, "building-003", "enduit jaune")
    assert (await snapshot(client, headers, ids, revision=second["revision_id"]))["entities"] \
        == original["entities"]


# ------------------------------------------------------------ AT-12 tenancy

async def test_catalogue_and_edits_are_tenant_scoped(client):
    _, headers = await make_user("a@test.dev")
    _, other = await make_user("b@test.dev")
    ids = await built_world(client, headers)
    assert (await client.get("/api/wf/v1/assets", headers=other)).json()["items"] == []
    missing = await client.get("/api/wf/v1/assets/roof-gable/versions/1.0.0", headers=other)
    assert missing.status_code == 404
    head = (await snapshot(client, headers, ids))["revision_id"]
    response = await edit(client, other, ids, "building-001", "enduit bleu", base=head)
    assert response.status_code == 404
    lock = await client.get(f"{base_url(ids)}/revisions/{head}/lock", headers=other)
    assert lock.status_code == 404


# -------------------------------------------------------------------- units

ENTITY = {"entity_id": "b", "components": {"dimensions_m": [10, 9, 12]}}


@pytest.mark.parametrize("prompt,fields,summary", [
    ("Enduit bleu", ["material"], "teinte bleu"),
    ("toiture grise", ["material"], "teinte gris"),
    ("façade blanche et plus ancienne", ["material"], "teinte blanc, aspect vieilli"),
    ("ajoute deux étages", ["geometry"], "+2 étages"),
    ("un étage de moins", ["geometry"], "−1 étage"),
    ("le bruit des vagues", ["audio"], "son de vagues"),
])
def test_intent_parser(prompt, fields, summary):
    intent = parse_intent(prompt, ENTITY)
    assert intent["fields"] == fields and intent["summary"] == summary


def test_typed_propagation_matches_kit_rules():
    assert impact.propagate({"entity": ["material"]}).keys() == {
        "entity", "local_material", "preview"}
    geometry = impact.propagate({"entity": ["geometry"]})
    assert "collision" in geometry and "nav" not in geometry
    assert "nav" in impact.propagate({"entity": ["bounds"]})
    assert impact.propagate({"entity": ["audio"]}).keys() == {
        "entity", "audio_source", "audio_mix"}


def test_rollback_diff_restores_exact_content():
    from app.domain.worldfactory.history import content_hash, diff_operations
    stages = [greybox.stage_terrain(1), greybox.stage_volumes(1), greybox.stage_roofs(1)]
    scene = {"entities": [], "assets": {}, "environment": {}, "playable": False,
             "provenance": {}}
    snapshots = []
    for stage in stages:
        binds = [{"op": "asset.bind", "asset_ref": s.asset_ref,
                  "asset": {"sha256": "0" * 64, "size_bytes": 1, "media_type": s.media_type}}
                 for s in stage.assets]
        scene = protocol.apply_operations(scene, binds + stage.operations)
        snapshots.append(scene)
    restored = protocol.apply_operations(snapshots[2], diff_operations(snapshots[2], snapshots[0]))
    assert content_hash(restored) == content_hash(snapshots[0])
