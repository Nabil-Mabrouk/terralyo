"""M5 gate (server side): approved Blender bundle, remote agent protocol,
enrichment DAG with cache reuse, deterministic placement, visual QA rules
with local fixes and best-version selection, perf finalisation, no_worker.

A fake agent drives the real HTTP protocol (claim, heartbeat, upload,
complete) with small valid GLBs and Blender-like reports, so the whole run
(assemble -> QA x3 -> play gate -> perf) executes without Blender. The real
Blender runner is exercised by `test_real_blender_calibration_is_one_metre`
when WF_BLENDER_PATH is set (skipped otherwise).
"""

import copy
import hashlib
import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.domain.worldfactory import enrich, jobs, qa
from app.domain.worldfactory.agent import frame_stats
from app.domain.worldfactory.blender import registry
from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.generators import gameplay
from app.domain.worldfactory.generators.glb import Material, MeshBuilder
from app.domain.worldfactory.models import Run, Task
from app.domain.worldfactory.runs import supervise
from tests.domain.conftest import drain_worker, make_user
from tests.domain.test_m2 import base_url, built_world, snapshot

pytestmark = pytest.mark.anyio
GREY = Material((0.6, 0.6, 0.6, 1.0), roughness=0.9, name="wf/plaster-cream")
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
HDR = b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 1 +X 1\n\x80\x80\x80\x80"
SPECIES_REPORT = {
    "plane-tree": {"trunk_h": 3.0, "crown": 4.2, "top": 13.0},
    "small-tree": {"trunk_h": 2.0, "crown": 1.4, "top": 6.0},
}


# ------------------------------------------------------------ fake Blender

def _box_glb(center, size) -> bytes:
    builder = MeshBuilder()
    builder.add_box(center, size, GREY, "part")
    return builder.to_glb()


def fake_blender(spec: dict) -> tuple[dict, dict[str, tuple[bytes, str]]]:
    """Report + files a real script would produce (geometry kept minimal)."""
    script, params = spec["script"], spec["params"]
    files: dict[str, tuple[bytes, str]] = {}
    assets: dict[str, dict] = {}

    def glb(name, center, size, **report):
        files[f"{name}.glb"] = (_box_glb(center, size), "model/gltf-binary")
        files[f"{name}.png"] = (b"\x89PNG\r\n\x1a\n" + name.encode(), "image/png")
        lo = [center[i] - size[i] / 2 for i in range(3)]
        hi = [center[i] + size[i] / 2 for i in range(3)]
        assets[name] = {"files": {"runtime": f"{name}.glb", "preview": f"{name}.png"},
                        "bounds_m": [lo, hi], "triangles": 12, **report}

    if script == "materials":
        glb("material-library", (0, 0.5, 0), (1, 1, 1), collision={"shape": "none"})
    elif script == "calibration":
        glb("calibration", (0, 0.5, 0), (1, 1, 1), cube_size_m=[1.0, 1.0, 1.0],
            collision={"shape": "none"})
    elif script == "sky":
        files["sky.hdr"] = (HDR, "image/vnd.radiance")
        assets["sky"] = {"files": {"runtime": "sky.hdr"}, "environment_intensity": 1.0,
                         "sun": {"intensity": 4.6, "direction": [0.5, 0.6, 0.6]},
                         "horizon_rgb": [0.6, 0.7, 0.8], "orientation_error_deg": 0.2,
                         "collision": {"shape": "none"}}
    elif script == "ground":
        half = params["road_width_m"] / 2
        walk = params["sidewalk_width_m"]
        glb("ground", (0, -0.25, 0), (220, 0.5, 220), collision={"shape": "mesh"},
            support_surfaces=[{"min": p["min"][:1] + [0.0] + p["min"][1:], "max":
                               p["max"][:1] + [0.02] + p["max"][1:], "top_m": 0.02}
                              for p in params["plazas"]])
        glb("street", (0, 0.075, 0), (2 * (half + walk), 0.15, 220), collision={"shape": "mesh"},
            support_surfaces=[
                {"min": [-half, 0, -110], "max": [half, 0.02, 110], "top_m": 0.02},
                {"min": [half, 0, -110], "max": [half + walk, 0.15, 110], "top_m": 0.15},
                {"min": [-half - walk, 0, -110], "max": [-half, 0.15, 110], "top_m": 0.15}])
    elif script == "building":
        w, h, d = params["width_m"], params["height_m"], params["depth_m"]
        glb("building", (0, (h + params["roof"]["height_m"]) / 2, 0),
            (w, h + params["roof"]["height_m"], d),
            collision={"shape": "box", "center": [0, h / 2, 0], "size": [w, h, d]},
            door={"center": [w / 2 + 0.05, 1.2, 0.0], "normal": [1, 0, 0], "width_m": 1.24},
            footprint_m=[w, d])
    elif script == "furniture":
        sizes = {"bench": (0.6, 0.86, 1.8), "street-lamp": (0.34, 4.4, 0.34),
                 "terrace-set": (1.7, 0.9, 0.7), "bollard": (0.22, 0.9, 0.22),
                 "planter": (1.0, 1.0, 0.55), "waste-bin": (0.5, 0.9, 0.5)}
        for name in params["items"]:
            sx, sy, sz = sizes[name]
            glb(name, (0, sy / 2, 0), (sx, sy, sz),
                collision={"shape": "box", "center": [0, sy / 2, 0], "size": [sx, sy, sz]},
                footprint_m=[sx, sz])
    elif script == "vegetation":
        for name in params["species"]:
            r = SPECIES_REPORT[name]
            c = r["crown"]
            glb(name, (0, r["top"] / 2, 0), (2 * c, r["top"], 2 * c),
                collision={"shape": "box", "center": [0, r["trunk_h"] / 2, 0],
                           "size": [0.5, r["trunk_h"], 0.5]},
                crown_m={"min": [-c, 0, -c], "max": [c, r["top"], c], "radius": c},
                lods=[{"level": 0, "triangles": 12}])
    return {"script": script, "assets": assets}, files


class FakeAgent:
    def __init__(self, client, token: str, name: str = "pc-test", luma=(0.45, 0.45, 0.45, 0.45)):
        self.client = client
        self.headers = {"Authorization": f"Bearer {token}", "X-WF-Agent": name}
        self.luma = list(luma)
        self.claims: list[dict] = []
        self.versions = {"blender": registry.BLENDER_VERSION,
                         "bundle_sha256": registry.APPROVED_BUNDLE_SHA256, "agent": "test"}

    async def claim(self, capabilities=("blender", "browser")):
        response = await self.client.post("/api/wf/v1/remote/claim", headers=self.headers,
                                          json={"capabilities": list(capabilities),
                                                "versions": self.versions})
        assert response.status_code in (200, 204), response.text
        return response.json() if response.status_code == 200 else None

    async def put(self, task, name, data, media):
        response = await self.client.put(
            f"/api/wf/v1/remote/tasks/{task['task_id']}/artifacts/{name}",
            params={"fence": task["fence"]}, content=data, headers={
                **self.headers, "Content-Type": media,
                "X-Content-SHA256": hashlib.sha256(data).hexdigest()})
        return response

    async def complete(self, task, report, seconds=1.0):
        response = await self.client.post(
            f"/api/wf/v1/remote/tasks/{task['task_id']}/complete", headers=self.headers,
            json={"fence": task["fence"], "report": report, "seconds": seconds,
                  "versions": self.versions})
        assert response.status_code == 200, response.text
        return response.json()

    async def run_one(self) -> bool:
        task = await self.claim()
        if task is None:
            return False
        self.claims.append(task)
        spec = task["spec"]
        if spec["kind"] == "blender":
            report, files = fake_blender(spec)
            for name, (data, media) in files.items():
                response = await self.put(task, name, data, media)
                assert response.status_code == 200, response.text
            result = await self.complete(task, report)
        elif spec["kind"] == "capture":
            snap = await self.client.get(f"/api/wf/v1/remote/tasks/{task['task_id']}/snapshot",
                                         params={"fence": task["fence"]}, headers=self.headers)
            assert snap.status_code == 200, snap.text
            scene = snap.json()["snapshot"]
            # Blobs of the captured revision are readable; anything else is not.
            sha = next(iter(scene["assets"].values()))["sha256"]
            ok = await self.client.get(f"/api/wf/v1/remote/tasks/{task['task_id']}/blobs/{sha}",
                                       params={"fence": task["fence"]}, headers=self.headers)
            assert ok.status_code == 200
            luma = self.luma.pop(0) if self.luma else 0.45
            views = []
            for camera in spec["cameras"]:
                await self.put(task, f"{camera['name']}.jpg", JPEG + camera["name"].encode(),
                               "image/jpeg")
                views.append({"name": camera["name"], "file": f"{camera['name']}.jpg",
                              "stats": {"mean_luma": luma, "clipped_high": 0.0,
                                        "clipped_low": 0.0}})
            result = await self.complete(task, {
                "revision_id": scene["revision_id"], "views": views, "missing_materials": [],
                "console_errors": [], "renderer": {"draw_calls": 120, "triangles": 250000}})
        else:
            frames = [16.0] * 990 + [40.0] * 10
            result = await self.complete(task, {
                "passes": [frame_stats(frames) for _ in range(spec["passes"])],
                "profile": {"viewport": [1920, 1080], "gpu": "Test GPU", "browser": "test"},
                "loaded_bytes": 12_000_000})
        assert result["status"] == "succeeded", result
        return True


async def drive(agent: FakeAgent, run_id: str, limit: int = 80) -> Run:
    for _ in range(limit):
        processed = await drain_worker(200)
        worked = await agent.run_one()
        async with SessionLocal() as db:
            run = await db.get(Run, run_id)
            if run.status in ("succeeded", "failed", "cancelled", "blocked", "partial"):
                return run
        if not processed and not worked:
            break
    raise AssertionError("run did not finish")


async def setup_world(client):
    _, headers = await make_user(f"owner-{uuid.uuid4().hex[:6]}@test.dev")
    ids = await built_world(client, headers)
    response = await client.post("/api/wf/v1/worker-tokens", headers=headers,
                                 json={"label": "PC", "capabilities": ["blender", "browser"]})
    assert response.status_code == 201, response.text
    return headers, ids, response.json()


async def start_enrich(client, headers, ids) -> dict:
    response = await client.post(f"{base_url(ids)}/enrich",
                                 headers={**headers, "Idempotency-Key": str(uuid.uuid4())})
    assert response.status_code == 202, response.text
    return response.json()


async def tasks_of(run_id: str) -> dict[str, Task]:
    async with SessionLocal() as db:
        rows = (await db.execute(select(Task).where(Task.run_id == run_id))).scalars().all()
        return {t.key: t for t in rows}


# ------------------------------------------------------------------- tests

def test_bundle_is_approved_and_params_are_validated():
    assert registry.check_bundle() == registry.APPROVED_BUNDLE_SHA256
    assert len(registry.APPROVED_BUNDLE_SHA256) == 64
    with pytest.raises(Exception):
        registry.validate_params("building", {"width_m": 9})  # missing fields
    with pytest.raises(Exception):
        registry.validate_params("furniture", {"items": ["rocket"]})
    a = jobs.blender_job("furniture", {"items": ["bench"]})
    b = jobs.blender_job("furniture", {"items": ["bench"]})
    c = jobs.blender_job("furniture", {"items": ["bench", "bollard"]})
    assert a == b and a["cache_key"] != c["cache_key"]
    assert a["assets"]["bench"].startswith("bench-") and a["assets"]["bench"].endswith(
        f"@{registry.GENERATOR_VERSION}")


def test_frame_stats():
    stats = frame_stats([16.0] * 99 + [50.0])
    assert stats["frames"] == 100 and stats["low1_fps"] == 20.0
    assert stats["avg_fps"] == round(100_000 / (99 * 16 + 50), 2) and stats["p50_ms"] == 16.0


async def test_tokens_are_owner_only_hashed_and_revocable(client):
    headers, ids, created = await setup_world(client)
    token = created["token"]
    assert token.startswith("wfw_") and "notice" in created
    listed = (await client.get("/api/wf/v1/worker-tokens", headers=headers)).json()["items"]
    assert listed[0]["status"] == "active" and "token" not in listed[0]
    # Another tenant cannot see it; a bad token is refused.
    _, other = await make_user("other-tenant@test.dev")
    assert (await client.get("/api/wf/v1/worker-tokens", headers=other)).json()["items"] == []
    bad = await client.post("/api/wf/v1/remote/claim", json={"capabilities": ["blender"]},
                            headers={"Authorization": f"Bearer {token[:-4]}abcd",
                                     "X-WF-Agent": "pc"})
    assert bad.status_code == 401
    bad_name = await client.post("/api/wf/v1/remote/claim", json={},
                                 headers={"Authorization": f"Bearer {token}",
                                          "X-WF-Agent": "PC Bureau!"})
    assert bad_name.status_code == 422
    revoked = await client.delete(f"/api/wf/v1/worker-tokens/{created['token_id']}",
                                  headers=headers)
    assert revoked.json()["status"] == "revoked"
    after = await client.post("/api/wf/v1/remote/claim", json={"capabilities": ["blender"]},
                              headers={"Authorization": f"Bearer {token}", "X-WF-Agent": "pc"})
    assert after.status_code == 401


async def test_enrich_requires_a_playable_head_and_blocks_without_worker(client, monkeypatch):
    headers, ids, _ = await setup_world(client)
    accepted = await start_enrich(client, headers, ids)
    assert accepted["blender_steps"] == 6 + 5 and accepted["reused_steps"] == 0
    tasks = await tasks_of(accepted["run_id"])
    assert tasks["materials"].capability == "blender"
    assert tasks["capture-1"].capability == "browser"
    assert tasks["perf"].depends_on == [tasks["validate"].id]
    busy = await client.post(f"{base_url(ids)}/enrich",
                             headers={**headers, "Idempotency-Key": str(uuid.uuid4())})
    assert busy.status_code == 409
    monkeypatch.setattr(get_wf_settings(), "no_worker_grace_seconds", 0.0)
    await supervise(SessionLocal)
    async with SessionLocal() as db:
        run = await db.get(Run, accepted["run_id"])
        assert run.status == "blocked" and run.blocked_reason.startswith("no_worker")


async def test_full_enrichment_with_remote_agent_qa_and_perf(client):
    headers, ids, created = await setup_world(client)
    before = await snapshot(client, headers, ids)
    accepted = await start_enrich(client, headers, ids)
    # Iteration 1 too dark -> exposure fix; then fine.
    agent = FakeAgent(client, created["token"], luma=(0.08, 0.45, 0.45))
    run = await drive(agent, accepted["run_id"])
    tasks = await tasks_of(accepted["run_id"])
    assert run.status == "succeeded", {k: (t.status, t.error) for k, t in tasks.items()
                                       if t.status != "succeeded"}

    scene = await snapshot(client, headers, ids)
    by_id = {e["entity_id"]: e for e in scene["entities"]}
    assert scene["stable_revision_id"] == scene["revision_id"] and scene["playable"]
    # Greybox replaced: Blender buildings, roofs removed, east facades turned.
    assert not any(e.startswith("roof-") for e in by_id)
    for entity_id in ("building-001", "building-004"):
        building = by_id[entity_id]
        assert building["asset_ref"].startswith("building-")
        assert building["transform"]["scale"] == [1.0, 1.0, 1.0]
        assert building["components"]["collision"]["shape"] == "box"
    assert by_id["building-004"]["transform"]["rotation_deg"][1] == 180.0
    assert by_id["terrain"]["asset_ref"].startswith("ground-")
    env = scene["environment"]
    assert env["materials"]["library"] in scene["assets"]
    assert env["sky"]["asset_ref"] in scene["assets"] and env["sky"]["sun_intensity"] == 4.6
    # QA: iteration 1 found and fixed local issues; review results are recorded.
    reviews = [tasks[f"review-{k}"].result for k in (1, 2, 3)]
    rules = reviews[0]["by_rule"]
    assert rules.get("support_height", 0) > 0 and rules.get("exposure") == 1
    assert reviews[0]["fixes"] and reviews[0]["score"] > reviews[1]["score"]
    assert env["lighting"]["exposure"] > 1.0  # brightened by the fix
    placed = [e for e in scene["entities"] if "placement" in e["components"]]
    assert placed and all(
        e["transform"]["position_m"][1] in (0.0, 0.02, 0.15) for e in placed)
    final = reviews[2]
    assert final["final"] and final["best"]["score"] == min(r["score"] for r in reviews)
    assert "remaining_issues" in final
    # Crowns no longer intersect facades in the kept version.
    assert final["by_rule"].get("crown_clearance", 0) == 0
    assert final["by_rule"].get("door_clearance", 0) == 0
    # Perf finalised with the hardware profile; target met with these frames.
    perf = tasks["perf"].result
    assert perf["met"] is True and perf["profile"]["gpu"] == "Test GPU"
    assert perf["summary"]["loaded_mb"] == 12.0
    # QA endpoint for the studio.
    panel = (await client.get(f"/api/wf/v1/runs/{accepted['run_id']}/qa", headers=headers)).json()
    assert [i["iteration"] for i in panel["iterations"]] == [1, 2, 3]
    view_sha = panel["iterations"][0]["views"][0]["sha256"]
    image = await client.get(f"/api/wf/v1/blobs/{view_sha}", headers=headers)
    assert image.status_code == 200 and image.headers["content-type"] == "image/jpeg"
    # Workers list shows the remote agent of this tenant.
    workers = (await client.get("/api/wf/v1/workers", headers=headers)).json()["items"]
    assert any(w["kind"] == "remote" and "blender" in w["capabilities"] for w in workers)
    assert before["revision_id"] != scene["revision_id"]

    # Second enrichment: every Blender step comes from the catalogue cache.
    again = await start_enrich(client, headers, ids)
    assert again["reused_steps"] == again["blender_steps"]
    tasks2 = await tasks_of(again["run_id"])
    assert tasks2["materials"].handler == "catalogue.reuse"
    run2 = await drive(FakeAgent(client, created["token"]), again["run_id"])
    assert run2.status == "succeeded"
    # The QA-corrected layout is kept: nothing removed by QA comes back.
    tasks2 = await tasks_of(again["run_id"])
    assert tasks2["assemble"].result["placed"] == []
    assert tasks2["review-1"].result["score"] == 0


async def test_protocol_rejects_stale_fence_wrong_media_and_bundle(client):
    headers, ids, created = await setup_world(client)
    await start_enrich(client, headers, ids)
    agent = FakeAgent(client, created["token"])
    task = await agent.claim(("blender",))
    assert task and task["spec"]["kind"] == "blender"
    assert task["spec"]["bundle_sha256"] == registry.APPROVED_BUNDLE_SHA256
    stale = await agent.put({**task, "fence": task["fence"] + 1}, "x.glb", _box_glb(
        (0, 0, 0), (1, 1, 1)), "model/gltf-binary")
    assert stale.status_code == 409
    wrong = await agent.put(task, "x.jpg", JPEG, "image/jpeg")
    assert wrong.status_code == 422  # a Blender job cannot upload JPEG captures
    corrupt = await agent.client.put(
        f"/api/wf/v1/remote/tasks/{task['task_id']}/artifacts/x.glb",
        params={"fence": task["fence"]}, content=b"glTF-not-really",
        headers={**agent.headers, "Content-Type": "model/gltf-binary",
                 "X-Content-SHA256": "0" * 64})
    assert corrupt.status_code == 422
    snap = await agent.client.get(f"/api/wf/v1/remote/tasks/{task['task_id']}/snapshot",
                                  params={"fence": task["fence"]}, headers=agent.headers)
    assert snap.status_code == 403  # snapshots only for browser jobs
    report, files = fake_blender(task["spec"])
    for name, (data, media) in files.items():
        await agent.put(task, name, data, media)
    agent.versions = {**agent.versions, "bundle_sha256": "f" * 64}
    result = await agent.client.post(
        f"/api/wf/v1/remote/tasks/{task['task_id']}/complete", headers=agent.headers,
        json={"fence": task["fence"], "report": report, "versions": agent.versions})
    assert result.json() == {"status": "failed", "error": "bundle_mismatch"}


# ------------------------------------------------------------ rule units

def _world(entities, reports, cameras=None):
    scene = {"entities": entities, "assets": {}, "environment": {"lighting": {"exposure": 1.0}}}
    return qa.World(scene, {}, reports, cameras or enrich.cameras(scene), 16 / 9)


def test_rules_fix_support_crowns_and_doors_locally():
    building = {"entity_id": "building-002", "parent_id": None, "asset_ref": "building-x@1.0.0",
                "transform": {"position_m": [-12.0, 0.0, 0.0], "rotation_deg": [0, 0, 0],
                              "scale": [1, 1, 1]},
                "components": {"collision": {"shape": "box", "center": [0, 5, 0],
                                             "size": [9.0, 10.0, 12.0]},
                               "generator": {"script": "building"},
                               "door": {"center": [4.55, 1.2, 0.0], "normal": [1, 0, 0],
                                        "width_m": 1.24}}}
    street = {"entity_id": "road-main", "parent_id": None, "asset_ref": "street-x@1.0.0",
              "transform": {"position_m": [0, 0, 0], "rotation_deg": [0, 0, 0],
                            "scale": [1, 1, 1]}, "components": {"collision": {"shape": "mesh"}}}
    reports = {
        "street-x@1.0.0": {"support_surfaces": [
            {"min": [-7.5, 0, -50], "max": [-4.0, 0.15, 50], "top_m": 0.15}]},
        "plane-x@1.0.0": {"crown_m": {"min": [-4.2, 0, -4.2], "max": [4.2, 13, 4.2]},
                          "collision": {"shape": "box", "center": [0, 1.5, 0],
                                        "size": [0.5, 3, 0.5]}},
        "small-tree-x@1.0.0": {"crown_m": {"min": [-1.4, 0, -1.4], "max": [1.4, 6, 1.4]},
                               "collision": {"shape": "box", "center": [0, 1, 0],
                                             "size": [0.4, 2, 0.4]}},
        "bench-x@1.0.0": {"collision": {"shape": "box", "center": [0, 0.43, 0],
                                        "size": [0.6, 0.86, 1.8]}},
    }
    tree = enrich._entity("tree-w-01", "plane-x@1.0.0", (-5.75, 0.0, 0.5), components={
        "collision": reports["plane-x@1.0.0"]["collision"],
        "placement": {"category": "vegetation", "kind": "plane-tree"}, "label": "Platane"})
    bench = enrich._entity("bench-01", "bench-x@1.0.0", (-6.6, 0.15, 0.2), components={
        "collision": reports["bench-x@1.0.0"]["collision"],
        "placement": {"category": "furniture", "kind": "bench"}, "label": "Banc"})
    world = _world([building, street, tree, bench], reports)
    capture = {"views": [], "missing_materials": [], "console_errors": [], "renderer": {}}
    issues = qa.evaluate(world, capture, "small-tree-x@1.0.0")
    by_rule = {i["rule"]: i for i in issues}
    assert by_rule["support_height"]["detail"]["fix"] == {"kind": "set_height", "y": 0.15}
    crown_fix = by_rule["crown_clearance"]["detail"]["fix"]
    assert crown_fix["kind"] in ("swap", "move")
    doors = [i for i in issues if i["rule"] == "door_clearance"]
    assert {i["severity"] for i in doors} == {"critical"}
    assert "bench-01" in {i["entity_id"] for i in doors}
    operations, applied = qa.fix_operations(world, issues)
    assert {a["rule"] for a in applied} >= {"support_height", "crown_clearance",
                                            "door_clearance"}
    upserts = {op["entity"]["entity_id"]: op["entity"] for op in operations
               if op["op"] == "entity.upsert"}
    assert set(upserts) <= {"tree-w-01", "bench-01"}  # local: nothing else touched
    fixed = copy.deepcopy([building, street]) + list(upserts.values())
    after = qa.evaluate(_world(fixed, reports), capture, "small-tree-x@1.0.0")
    assert not [i for i in after if i["rule"] in ("door_clearance", "support_height")]
    assert qa.score(after) < qa.score(issues)


def test_exposure_rule_and_score():
    world = _world([], {})
    dark = {"views": [{"name": "rue", "stats": {"mean_luma": 0.1}}], "missing_materials": ["wf/x"],
            "console_errors": [], "renderer": {"triangles": 2_000_000}}
    issues = qa.rule_image(world, dark, 1.0)
    rules = {i["rule"]: i for i in issues}
    assert rules["exposure"]["detail"]["fix"]["exposure"] > 1.0
    assert rules["missing_material"]["severity"] == "critical"
    assert "triangle_budget" in rules
    assert qa.score(issues) == 1 + 10 + 4


def test_placer_is_deterministic_and_on_flat_ground():
    reports = {k: {"asset_ref": f"{k}-x@1.0.0", "report": {"collision": {
        "shape": "box", "center": [0, 0.5, 0], "size": [0.5, 1, 0.5]}}}
        for k in enrich.FURNITURE + enrich.SPECIES}
    a = enrich.initial_placements(reports)
    assert a == enrich.initial_placements(reports)
    ids = [e["entity_id"] for e in a]
    assert len(ids) == len(set(ids))
    assert all(e["transform"]["position_m"][1] == 0.0 for e in a)
    assert any(e["entity_id"].startswith("terrace-") for e in a)
    # The café door zone receives a terrace set on purpose: the QA must catch it.
    px = gameplay.PAVILION_POS[0] - gameplay.HALF
    assert any(abs(e["transform"]["position_m"][0] - (px - 1.6)) < 0.01 for e in a)


@pytest.mark.skipif(not os.environ.get("WF_BLENDER_PATH"), reason="WF_BLENDER_PATH not set")
async def test_real_blender_calibration_is_one_metre(tmp_path: Path):
    from app.domain.worldfactory.blender import runner

    result = await runner.run("calibration", {}, tmp_path, timeout_s=300)
    asset = result.report["assets"]["calibration"]
    assert asset["cube_size_m"] == [1.0, 1.0, 1.0]
    assert result.versions["blender"] == registry.BLENDER_VERSION
    assert "calibration.glb" in result.outputs


def test_perf_excludes_throttled_passes():
    from app.domain.worldfactory.runs import TaskContext

    job = {"target": {"fps": 30, "low_1pct_fps": 24}, "width": 1920, "height": 1080}
    ctx = TaskContext(task_id="t", run_id="r", tenant_id="x", world_id="w", branch_id="b",
                      seed=1, handler="qa.perf", inputs={"job": job}, fence=1)
    good = frame_stats([16.0] * 1000)
    throttled = {**frame_stats([1016.0] * 59), "hidden_s": 58.0}
    profile = {"viewport": [1920, 1080], "gpu": "GPU"}
    result = qa.finalize_perf(ctx, {"passes": [good, throttled], "profile": profile},
                              seconds=1, versions={}).result
    assert result["valid_passes"] == 1 and result["met"] is False
    assert result["summary"]["avg_fps_min"] == 62.5
    assert "1/2 passes valides" in result["verdict"]
    only_bad = qa.finalize_perf(ctx, {"passes": [throttled], "profile": profile},
                                seconds=1, versions={}).result
    assert only_bad["verdict"].startswith("mesure invalide") and only_bad["met"] is False
    full = qa.finalize_perf(ctx, {"passes": [good, good], "profile": profile},
                            seconds=1, versions={}).result
    assert full["met"] is True and full["verdict"] == "cible atteinte"
