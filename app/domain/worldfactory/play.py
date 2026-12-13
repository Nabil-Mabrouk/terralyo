"""Play layer (M4): gameplay setup, play gate + stable promotion, play saves.

- `gameplay.setup` adds the café pavilion, its hinged door, a lantern to pick
  up, the fountain (switchable spatial sound), the spawn point, and gives every
  existing mesh entity an explicit collision policy. Idempotent: nothing to
  change -> no revision.
- `play.validate` runs the structural gate on the CURRENT work head and, if it
  passes, moves stable_head to it (compare-and-swap: refused if the work head
  moved in between). A failing gate fails the task: stable_head stays.
- Saves: one per user and branch, tied to the stable revision they were taken
  on; the client migrates them to a newer stable head (playSave.ts).
"""

import copy
import json
import math
import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.worldfactory import catalogue, journal
from app.domain.worldfactory.edits import asset_bounds, ensure_ambience
from app.domain.worldfactory.errors import WFError, conflict, not_found, unprocessable
from app.domain.worldfactory.generators import gameplay
from app.domain.worldfactory.blobs import read_blob_bytes
from app.domain.worldfactory.generators.glb import height_at, parse_glb, read_triangles
from app.domain.worldfactory.models import Blob, Branch, PlaySave, Revision, utcnow
from app.domain.worldfactory.runs import TaskContext, TaskOutcome, add_run
from app.domain.worldfactory.tenancy import WFContext
from app.domain.worldfactory.worlds import get_branch

SETUP_STEP = gameplay.SETUP_STEP
VALIDATE_STEP = gameplay.VALIDATE_STEP
SAVE_SCHEMA_VERSION = 1
MAX_SAVE_BYTES = 16_384
MAX_SAVE_ENTITIES = 200


async def _head_scene(db: AsyncSession, ctx: TaskContext) -> tuple[Branch, Revision, dict]:
    branch = (
        await db.execute(select(Branch).where(Branch.id == ctx.branch_id,
                                              Branch.tenant_id == ctx.tenant_id))
    ).scalar_one()
    revision = await journal.load_revision(db, ctx.tenant_id, branch.work_head)
    scene = journal.scene_from_manifest(
        revision.manifest, world_id=ctx.world_id, branch_id=ctx.branch_id,
        revision_id=revision.id, stable_revision_id=branch.stable_head, watermark=0)
    return branch, revision, scene


async def gameplay_setup(factory: async_sessionmaker[AsyncSession],
                         ctx: TaskContext) -> TaskOutcome:
    started = time.perf_counter()
    reuse: dict[str, list[str]] = {"reused": [], "created": []}
    binds: list[dict] = []
    async with factory() as db:
        _, revision, scene = await _head_scene(db, ctx)
        for asset_ref, (build, category, tags) in gameplay.ASSETS.items():
            resolved = await catalogue.ensure_generated(
                db, ctx.tenant_id, asset_ref=asset_ref, build=build, validate=parse_glb,
                media_type="model/gltf-binary", category=category, tags=list(tags),
                cache_inputs={"generator": gameplay.GENERATOR_ID,
                              "generator_version": gameplay.GENERATOR_VERSION,
                              "asset_ref": asset_ref, "params": {}})
            reuse["reused" if resolved.reused else "created"].append(asset_ref)
            descriptor = catalogue.descriptor(resolved.version)
            if scene["assets"].get(asset_ref) != descriptor:
                binds.append({"op": "asset.bind", "asset_ref": asset_ref, "asset": descriptor})
        audio_ref, resolved = await ensure_ambience(db, ctx.tenant_id, "fountain")
        reuse["reused" if resolved.reused else "created"].append(audio_ref)
        if audio_ref not in scene["assets"]:
            binds.append({"op": "asset.bind", "asset_ref": audio_ref,
                          "asset": catalogue.descriptor(resolved.version)})
        await db.commit()

    existing = {e["entity_id"]: e for e in scene["entities"]}
    upserts: list[dict] = []
    added: list[str] = []
    for entity in gameplay.gameplay_entities(audio_ref):
        if existing.get(entity["entity_id"]) != entity:
            upserts.append(entity)
            added.append(entity["entity_id"])
    colliders: list[str] = []
    gameplay_ids = {e["entity_id"] for e in upserts}
    for entity_id, entity in existing.items():
        if entity_id in gameplay_ids or (entity.get("components") or {}).get("collision"):
            continue
        updated = copy.deepcopy(entity)
        updated.setdefault("components", {})["collision"] = gameplay.collision_for(entity)
        upserts.append(updated)
        colliders.append(entity_id)
    if not upserts and not revision.playable:
        # Same content, not yet flagged playable (e.g. restored revision):
        # re-assert the spawn so the gate runs on a playable revision.
        upserts.append(existing["spawn-point"])
    operations = binds + [{"op": "entity.upsert", "entity": e} for e in upserts]
    touched = [e["entity_id"] for e in upserts]
    result = {"generator": f"{gameplay.GENERATOR_ID}@{gameplay.GENERATOR_VERSION}",
              "added_or_updated": added, "colliders_declared": colliders,
              "catalogue": reuse, "external_cost": "0",
              "duration_ms": round((time.perf_counter() - started) * 1000, 1)}
    if not operations:
        result["unchanged"] = True
        return TaskOutcome(result=result)
    return TaskOutcome(
        operations=operations,
        reason=(f"Jouabilité : {len(added)} élément(s) de jeu, "
                f"{len(colliders)} collision(s) déclarée(s)"),
        playable=True,
        base_revision=revision.id,
        impact={"entities": touched, "chunks": [gameplay.CHUNK], "aabb": None},
        result=result,
    )


async def exact_heights(db: AsyncSession, tenant_id: str, scene: dict,
                        bounds: dict) -> dict[str, list[float | None]]:
    """Real surface heights under the spawn capsule, for mesh colliders near it.

    Only meshes in the simple layout of our own GLB writer are measured
    (glb.read_triangles); any other mesh keeps the bounding-box judgement.
    """
    entities = {e["entity_id"]: e for e in scene["entities"]}
    spawns = [e for e in entities.values() if "spawn" in (e.get("components") or {})]
    if len(spawns) != 1:
        return {}
    matrices = gameplay.world_matrices(entities)
    m = matrices[spawns[0]["entity_id"]]
    sx, sz = m[0][3], m[2][3]
    reach = gameplay.PLAYER_RADIUS + 0.01
    samples = gameplay.capsule_samples(sx, sz)
    out: dict[str, list[float | None]] = {}
    for eid, lo, hi in gameplay.solid_aabbs(scene, bounds):
        entity = entities[eid]
        collision = (entity.get("components") or {}).get("collision") or {}
        if collision.get("shape") != "mesh" or eid in out:
            continue
        if not (lo[0] - reach <= sx <= hi[0] + reach and lo[2] - reach <= sz <= hi[2] + reach):
            continue
        asset = scene["assets"].get(entity["asset_ref"]) or {}
        blob = await db.get(Blob, asset.get("sha256"))
        if blob is None:
            continue
        triangles = read_triangles(await read_blob_bytes(db, blob))
        if triangles is None:
            continue
        w = matrices[eid]
        world = [tuple(tuple(w[i][0] * p[0] + w[i][1] * p[1] + w[i][2] * p[2] + w[i][3]
                             for i in range(3)) for p in tri) for tri in triangles]
        out[eid] = [height_at(world, x, z) for x, z in samples]
    return out


async def play_validate(factory: async_sessionmaker[AsyncSession],
                        ctx: TaskContext) -> TaskOutcome:
    started = time.perf_counter()
    async with factory() as db:
        branch, revision, scene = await _head_scene(db, ctx)
        bounds = await asset_bounds(db, ctx.tenant_id, scene)
        heights = await exact_heights(db, ctx.tenant_id, scene, bounds)
    if not revision.playable:
        raise unprocessable("not_playable",
                            "la révision de travail n'est pas marquée jouable "
                            "(lancez « Rendre jouable »)")
    report = gameplay.validate_scene(scene, bounds, heights)
    report["revision_id"] = revision.id
    report["duration_ms"] = round((time.perf_counter() - started) * 1000, 1)
    if not report["ok"]:
        failed = [f"{c['name']} ({c['detail']})" for c in report["checks"] if not c["ok"]]
        raise WFError(422, "play_gate_failed",
                      "gate jouable refusée : " + "; ".join(failed), report)
    if branch.stable_head == revision.id:
        report["already_stable"] = True
        return TaskOutcome(result=report)
    return TaskOutcome(result=report, base_revision=revision.id, promote=True)


HANDLERS = {"gameplay.setup": gameplay_setup, "play.validate": play_validate}


async def create_playable_run(db: AsyncSession, ctx: WFContext, world_id: str,
                              branch_id: str) -> dict:
    await get_branch(db, ctx, world_id, branch_id)
    branch = await journal.lock_branch(db, branch_id, ctx.tenant_id)
    if branch.active_mutation_run is not None:
        raise conflict("branch_busy", "a run is already modifying this branch",
                       {"run_id": branch.active_mutation_run})
    run, _ = await add_run(db, branch, kind="playable", plan=[SETUP_STEP, VALIDATE_STEP],
                           budget={"mode": "LOCAL_ONLY", "currency": "USD", "maximum": "0"},
                           inputs={})
    await db.flush()
    return {"run_id": run.id, "world_id": world_id, "branch_id": branch_id,
            "urls": {"run": f"/api/wf/v1/runs/{run.id}"}}


# ----------------------------------------------------------------------- saves

def _finite(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(value)


def validate_save_state(state: object) -> dict:
    """Strict shape, size cap; no free-form data beyond ids and flags."""
    if not isinstance(state, dict):
        raise unprocessable("validation_error", "state must be an object")
    if len(json.dumps(state)) > MAX_SAVE_BYTES:
        raise WFError(413, "save_too_large", f"save larger than {MAX_SAVE_BYTES} bytes")
    allowed = {"player", "entities", "inventory", "play_time_s"}
    if set(state) - allowed:
        raise unprocessable("validation_error", f"unknown fields {sorted(set(state) - allowed)}")
    player = state.get("player")
    if not isinstance(player, dict) or set(player) - {"position_m", "yaw_deg", "pitch_deg"}:
        raise unprocessable("validation_error", "player: position_m, yaw_deg, pitch_deg")
    position = player.get("position_m")
    if not (isinstance(position, list) and len(position) == 3 and all(map(_finite, position))
            and all(abs(v) < 10_000 for v in position)):
        raise unprocessable("validation_error", "player.position_m: 3 finite numbers")
    for key in ("yaw_deg", "pitch_deg"):
        if key in player and not _finite(player[key]):
            raise unprocessable("validation_error", f"player.{key} must be a finite number")
    entities = state.get("entities", {})
    if not isinstance(entities, dict) or len(entities) > MAX_SAVE_ENTITIES:
        raise unprocessable("validation_error", "entities: object, at most 200 entries")
    for entity_id, flags in entities.items():
        if not (isinstance(entity_id, str) and 0 < len(entity_id) <= 120
                and isinstance(flags, dict)
                and set(flags) <= {"open", "taken", "audio_on"}
                and all(isinstance(v, bool) for v in flags.values())):
            raise unprocessable("validation_error", f"entities[{entity_id!r}]: boolean flags only")
    inventory = state.get("inventory", [])
    if not (isinstance(inventory, list) and len(inventory) <= 50
            and all(isinstance(i, str) and 0 < len(i) <= 120 for i in inventory)):
        raise unprocessable("validation_error", "inventory: list of item ids")
    if "play_time_s" in state and not (_finite(state["play_time_s"])
                                       and state["play_time_s"] >= 0):
        raise unprocessable("validation_error", "play_time_s must be >= 0")
    return state


def save_wire(save: PlaySave, branch: Branch) -> dict:
    return {"revision_id": save.revision_id, "schema_version": save.schema_version,
            "state": save.state, "stable_revision_id": branch.stable_head,
            "updated_at": save.updated_at.isoformat() if save.updated_at else None}


async def get_save(db: AsyncSession, ctx: WFContext, world_id: str, branch_id: str) -> dict:
    branch = await get_branch(db, ctx, world_id, branch_id)
    save = (
        await db.execute(select(PlaySave).where(
            PlaySave.tenant_id == ctx.tenant_id, PlaySave.branch_id == branch.id,
            PlaySave.user_id == ctx.user_id))
    ).scalar_one_or_none()
    if save is None:
        raise not_found("save")
    return save_wire(save, branch)


async def put_save(db: AsyncSession, ctx: WFContext, world_id: str, branch_id: str,
                   body: dict) -> dict:
    branch = await get_branch(db, ctx, world_id, branch_id)
    if not isinstance(body, dict) or set(body) - {"revision_id", "schema_version", "state"}:
        raise unprocessable("validation_error", "body: revision_id, schema_version, state")
    if body.get("schema_version", SAVE_SCHEMA_VERSION) != SAVE_SCHEMA_VERSION:
        raise unprocessable("unsupported_schema", f"schema_version {SAVE_SCHEMA_VERSION} only")
    state = validate_save_state(body.get("state"))
    revision_id = body.get("revision_id")
    revision = (
        await db.execute(select(Revision).where(
            Revision.id == revision_id, Revision.branch_id == branch.id,
            Revision.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none() if isinstance(revision_id, str) else None
    if revision is None:
        raise not_found("revision")
    if revision.status != "validated":
        # Saves are taken in play mode, which only ever runs a stable revision.
        raise unprocessable("not_stable", "a save must reference a stable (validated) revision")
    save = (
        await db.execute(select(PlaySave).where(
            PlaySave.tenant_id == ctx.tenant_id, PlaySave.branch_id == branch.id,
            PlaySave.user_id == ctx.user_id).with_for_update())
    ).scalar_one_or_none()
    if save is None:
        save = PlaySave(tenant_id=ctx.tenant_id, branch_id=branch.id, user_id=ctx.user_id,
                        revision_id=revision.id, schema_version=SAVE_SCHEMA_VERSION, state=state)
        db.add(save)
    else:
        save.revision_id = revision.id
        save.state = state
        save.updated_at = utcnow()
    await db.flush()
    return save_wire(save, branch)
