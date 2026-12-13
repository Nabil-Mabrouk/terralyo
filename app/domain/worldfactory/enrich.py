"""Enrichment run (M5): from the playable greybox to a detailed world.

Plan (a DAG, every step visible in the run panel):
  Blender, in parallel: material library, Nishita sky, calibration scene,
  ground + street, one parametric building per greybox volume, street
  furniture, trees with LODs (each step is `catalogue.reuse` when every
  asset it would publish is already catalogued with the same cache key);
  `enrich.assemble` (CPU): one revision swapping the greybox for the
  generated assets, adding trees and furniture, binding the material
  library, the sky and the lighting;
  visual QA, bounded: capture-k (browser worker) -> review-k (CPU rules +
  local fixes), k = 1..WF_QA_MAX_ITERATIONS; the last review keeps the best
  iteration;
  `play.validate`: the play gate promotes the stable head;
  `qa.perf` (browser worker): frame-time profile of the stable revision.

The placement of trees and furniture is deliberately simple (footprints on a
flat ground, regular spacing); the QA rules check the full volumes (crowns
against facades, door clearance, support height) and correct locally. The
QA's findings are therefore expected — and reported — not hidden.
"""

import copy
import math
import random
import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.worldfactory import catalogue, jobs, journal
from app.domain.worldfactory.blender import registry
from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.errors import conflict, unprocessable
from app.domain.worldfactory.generators import gameplay, greybox
from app.domain.worldfactory.blobs import grant_world_blobs
from app.domain.worldfactory.models import Branch, Task
from app.domain.worldfactory.runs import TaskContext, TaskOutcome, add_run
from app.domain.worldfactory.tenancy import WFContext
from app.domain.worldfactory.worlds import get_branch, get_world

PLACER = "terralyo.placer@1.0.0"
SIDEWALK_M = 3.5  # carriageway edge to the building line
SIDEWALK_H = 0.15
WALLS = ["plaster-cream", "plaster-rose", "stone-limestone", "plaster-grey", "brick-red"]
SHUTTERS = ["shutter-green", "shutter-blue", "shutter-grey", "none"]
FURNITURE = ["bench", "street-lamp", "terrace-set", "bollard", "planter", "waste-bin"]
SPECIES = ["plane-tree", "small-tree"]
CAPTURE_SIZE = (1280, 720)


# --------------------------------------------------------------------- reading

def _buildings(scene: dict) -> list[dict]:
    """Greybox (or already enriched) buildings: entities with dimensions."""
    entities = {e["entity_id"]: e for e in scene["entities"]}
    out = []
    for entity in sorted(entities.values(), key=lambda e: e["entity_id"]):
        components = entity.get("components") or {}
        if "dimensions_m" not in components or entity.get("parent_id"):
            continue
        roof = components.get("roof")
        roof_ids = [e["entity_id"] for e in entities.values()
                    if e.get("parent_id") == entity["entity_id"]
                    and "roof" in (e.get("components") or {})]
        if roof is None and roof_ids:
            roof = entities[roof_ids[0]]["components"]["roof"]
        out.append({"entity": entity, "roof": roof, "roof_ids": roof_ids})
    return out


def building_params(seed: int, index: int, item: dict) -> dict:
    entity = item["entity"]
    components = entity["components"]
    width, height, depth = (float(v) for v in components["dimensions_m"])
    style = dict(components.get("style") or {})
    if not style:
        rng = random.Random(seed * 1000 + index)
        wall = "plaster-ochre" if "ochre" in entity["asset_ref"] else rng.choice(WALLS)
        style = {"wall": wall, "shutters": rng.choice(SHUTTERS),
                 "ground_floor": "shop" if index % 2 == 0 else "residential",
                 "balconies": rng.random() < 0.6}
    roof_height = float((item["roof"] or {}).get("height_m") or min(4.0, width * 0.35))
    roof_type = (components.get("roof") or {}).get("type") or ("hip" if index in (1, 3)
                                                                else "gable")
    return {"width_m": round(width, 3), "depth_m": round(depth, 3), "height_m": round(height, 3),
            "roof": {"type": roof_type, "height_m": round(max(0.5, min(8.0, roof_height)), 3)},
            "style": style, "seed": seed * 10 + index}


def ground_params(scene: dict) -> dict:
    buildings = _buildings(scene)
    east = [b["entity"] for b in buildings if b["entity"]["transform"]["position_m"][0] > 0]
    north = [b for b in east if b["transform"]["position_m"][2] < 0]
    south = [b for b in east if b["transform"]["position_m"][2] > 0]

    def edge(entity, sign):
        z = entity["transform"]["position_m"][2]
        return z + sign * float(entity["components"]["dimensions_m"][2]) / 2

    z0 = max((edge(b, 1) for b in north), default=-6.5)
    z1 = min((edge(b, -1) for b in south), default=6.5)
    edge_x = greybox.ROAD_WIDTH_M / 2 + SIDEWALK_M
    return {"world_size_m": greybox.WORLD_SIZE_M, "road_width_m": greybox.ROAD_WIDTH_M,
            "sidewalk_width_m": SIDEWALK_M, "sidewalk_height_m": SIDEWALK_H,
            "plazas": [{"min": [round(edge_x, 3), round(z0 + 0.3, 3)],
                        "max": [38.0, round(z1 - 0.3, 3)]}]}


def cameras(scene: dict) -> list[dict]:
    """Four fixed views (same every iteration) + the calibration view."""
    buildings = _buildings(scene)
    west = [b["entity"] for b in buildings if b["entity"]["transform"]["position_m"][0] < 0]
    target = min(west, key=lambda e: abs(e["transform"]["position_m"][2]), default=None)
    if target is not None:
        tx, _, tz = target["transform"]["position_m"]
        h = float(target["components"]["dimensions_m"][1])
        facade_x = tx + float(target["components"]["dimensions_m"][0]) / 2
        facade = {"position": [facade_x + 9.0, 1.7, tz + 4.0], "target": [facade_x, h * 0.45, tz]}
    else:
        facade = {"position": [4.0, 1.7, 6.0], "target": [-8.0, 4.0, 0.0]}
    return [
        {"name": "rue", "label": "Rue (hauteur d'homme, vers le nord)",
         "position": [0.0, 1.7, 36.0], "target": [0.0, 3.0, 0.0], "fov": 60},
        {"name": "aerienne", "label": "Vue aérienne",
         "position": [58.0, 46.0, 52.0], "target": [6.0, 0.0, 0.0], "fov": 50},
        {"name": "place", "label": "Place, fontaine et café",
         "position": [12.0, 1.7, -3.5], "target": [30.0, 2.0, 1.0], "fov": 60},
        {"name": "facade", "label": "Façade (matériaux)", **facade, "fov": 55},
    ]


PERF_PATH = [[0.0, 1.7, 40.0], [0.0, 1.7, 10.0], [8.0, 1.7, 2.0], [20.0, 1.7, -2.5],
             [25.0, 1.7, 3.5], [10.0, 1.7, 3.0], [0.0, 1.7, -10.0], [0.0, 1.7, -40.0],
             [-2.0, 1.7, -20.0], [0.0, 1.7, 40.0]]


# ---------------------------------------------------------------------- plan

async def create_enrich_run(db: AsyncSession, ctx: WFContext, world_id: str,
                            branch_id: str) -> dict:
    await get_branch(db, ctx, world_id, branch_id)
    world = await get_world(db, ctx, world_id)
    if world.input_mode == "address":
        # The M5 enrichment places Blender kits on the fictional block's layout;
        # real buildings are enriched by D032 (materials and roofs from BD TOPO).
        raise unprocessable("not_available_for_real_place",
                            "l'enrichissement Blender d'un lieu réel arrive avec D032 (M6)")
    branch = await journal.lock_branch(db, branch_id, ctx.tenant_id)
    if branch.active_mutation_run is not None:
        raise conflict("branch_busy", "a run is already modifying this branch",
                       {"run_id": branch.active_mutation_run})
    revision = await journal.load_revision(db, ctx.tenant_id, branch.work_head)
    if not revision.playable:
        raise conflict("not_playable", "rendez d'abord le monde jouable (M4)")
    registry.check_bundle()  # the server only plans approved scripts
    scene = journal.scene_from_manifest(revision.manifest, world_id=world_id, branch_id=branch_id,
                                        revision_id=revision.id,
                                        stable_revision_id=branch.stable_head, watermark=0)
    world_seed = int(scene["environment"].get("seed") or 0)
    sun = scene["environment"].get("sun") or {}
    buildings = _buildings(scene)
    if not buildings:
        raise unprocessable("no_buildings", "aucun bâtiment à détailler")

    blender_steps: list[tuple[str, str, dict, int]] = [
        ("materials", "Matériaux PBR (bibliothèque partagée)",
         jobs.blender_job("materials", {"size": 1024, "seed": 7}), 3),
        ("sky", "Ciel physique Nishita (HDR)",
         jobs.blender_job("sky", {"sun_azimuth_deg": float(sun.get("azimuth_deg", 220.0)),
                                  "sun_elevation_deg": float(sun.get("elevation_deg", 38.0)),
                                  "width": 1024}), 1),
        ("calibration", "Scène de calibration (cube 1 m, sphères)",
         jobs.blender_job("calibration", {}), 1),
        ("ground", "Sol, rue et place", jobs.blender_job("ground", ground_params(scene)), 1),
        ("furniture", "Mobilier urbain", jobs.blender_job("furniture", {"items": FURNITURE}), 1),
        ("vegetation", "Arbres (3 niveaux de détail)",
         jobs.blender_job("vegetation", {"species": SPECIES, "seed": 11}), 2),
    ]
    for index, item in enumerate(buildings):
        entity_id = item["entity"]["entity_id"]
        params = building_params(world_seed, index, item)
        blender_steps.append((f"bldg-{entity_id}", f"Bâtiment {entity_id[-3:]} (Blender)",
                              jobs.blender_job("building", params), 2))

    steps: list[dict] = []
    reused = 0
    for key, title, job, weight in blender_steps:
        cached = await jobs.cached_assets(db, ctx.tenant_id, job)
        reused += cached is not None
        steps.append({"key": key, "title": title + (" — réutilisé" if cached else ""),
                      "handler": "catalogue.reuse" if cached else "blender.run",
                      "capability": "cpu" if cached else "blender", "weight": weight,
                      "timeout_seconds": 60 if cached else 900, "inputs": {"job": job}})
    blender_keys = [s["key"] for s in steps]
    steps.append({"key": "assemble", "handler": "enrich.assemble", "weight": 2,
                  "title": "Assemblage : bâtiments, végétation, mobilier, lumière",
                  "depends_on": blender_keys,
                  "inputs": {"buildings": [b["entity"]["entity_id"] for b in buildings]}})
    views = cameras(scene)
    previous = "assemble"
    iterations = get_wf_settings().qa_max_iterations
    for k in range(1, iterations + 1):
        steps.append({"key": f"capture-{k}", "handler": "qa.capture", "capability": "browser",
                      "title": f"QA {k}/{iterations} : captures réelles (4 vues)", "weight": 2,
                      "timeout_seconds": 420, "depends_on": [previous],
                      "inputs": {"job": {"kind": "capture", "iteration": k,
                                         "width": CAPTURE_SIZE[0], "height": CAPTURE_SIZE[1],
                                         "cameras": views}}})
        steps.append({"key": f"review-{k}", "handler": "qa.review", "weight": 1,
                      "title": (f"QA {k}/{iterations} : règles et corrections locales"
                                if k < iterations else
                                f"QA {k}/{iterations} : bilan, meilleure version"),
                      "depends_on": [f"capture-{k}"],
                      "inputs": {"iteration": k, "final": k == iterations}})
        previous = f"review-{k}"
    steps.append({"key": "validate", "handler": "play.validate", "weight": 1,
                  "title": "Validation jouable et promotion stable", "depends_on": [previous]})
    steps.append({"key": "perf", "handler": "qa.perf", "capability": "browser", "weight": 2,
                  "title": "Profil de performance (3 × 60 s, 1080p)", "timeout_seconds": 600,
                  "depends_on": ["validate"],
                  "inputs": {"job": {"kind": "perf", "width": 1920, "height": 1080,
                                     "warmup_s": 10, "duration_s": 60, "passes": 3,
                                     "path": PERF_PATH,
                                     "target": {"fps": 30, "low_1pct_fps": 24}}}})
    run, _ = await add_run(db, branch, kind="enrich", plan=steps,
                           budget={"mode": "LOCAL_ONLY", "currency": "USD", "maximum": "0"},
                           inputs={})
    await db.flush()
    return {"run_id": run.id, "world_id": world_id, "branch_id": branch_id,
            "blender_steps": len(blender_steps), "reused_steps": reused,
            "urls": {"run": f"/api/wf/v1/runs/{run.id}"}}


# ------------------------------------------------------------------ placement

def _entity(entity_id: str, asset_ref: str, position, *, yaw: float = 0.0,
            components: dict) -> dict:
    return {"entity_id": entity_id, "parent_id": None, "asset_ref": asset_ref,
            "transform": {"position_m": [round(v, 3) for v in position],
                          "rotation_deg": [0.0, round(yaw, 2), 0.0], "scale": [1.0, 1.0, 1.0]},
            "overrides": {}, "components": components, "initial_state": {},
            "chunk_id": greybox.CHUNK}


def initial_placements(assets: dict[str, dict]) -> list[dict]:
    """Simple deterministic placer: footprints on flat ground (y = 0), regular
    spacing along the street, benches around the fountain, a café terrace."""
    out: list[dict] = []
    edge = greybox.ROAD_WIDTH_M / 2

    def place(entity_id, kind, category, position, yaw=0.0, label=""):
        asset = assets[kind]
        out.append(_entity(entity_id, asset["asset_ref"], position, yaw=yaw, components={
            "label": label or kind,
            "collision": asset["report"]["collision"],
            "placement": {"category": category, "kind": kind, "placer": PLACER},
        }))

    for side, tag in ((-1, "w"), (1, "e")):
        for i, z in enumerate(range(-40, 41, 9)):
            if abs(z) < 3:
                continue
            place(f"tree-{tag}-{i + 1:02d}", "plane-tree", "vegetation",
                  (side * (edge + 1.75), 0.0, float(z) + 0.5), label="Platane")
        for i, z in enumerate((-36.0, -18.0, 4.5, 18.0, 36.0)):
            place(f"lamp-{tag}-{i + 1:02d}", "street-lamp", "furniture",
                  (side * (edge + 0.55), 0.0, z), label="Lampadaire")
    fx, _, fz = gameplay.FOUNTAIN_POS
    for i, (dx, dz) in enumerate(((0.0, -4.0), (0.0, 4.0), (-4.0, 0.0))):
        yaw = math.degrees(math.atan2(dz, -dx))  # seat (+X) faces the fountain
        place(f"bench-{i + 1:02d}", "bench", "furniture", (fx + dx, 0.0, fz + dz), yaw=yaw,
              label="Banc")
    for i, dz in enumerate((-3.2, 3.2)):
        place(f"bin-{i + 1:02d}", "waste-bin", "furniture", (fx - 3.4, 0.0, fz + dz),
              label="Corbeille")
    px, _, pz = gameplay.PAVILION_POS
    front = px - gameplay.HALF - 1.6
    for i, dz in enumerate((-2.6, 0.3, 2.9)):
        place(f"terrace-{i + 1:02d}", "terrace-set", "furniture", (front, 0.0, pz + dz),
              yaw=90.0, label="Terrasse du café")
    for i, dz in enumerate((-3.0, -1.0, 1.0, 3.0)):
        place(f"bollard-{i + 1:02d}", "bollard", "furniture",
              (edge + SIDEWALK_M + 0.6, 0.0, dz), label="Borne")
    for i, dz in enumerate((-gameplay.HALF - 0.8, gameplay.HALF + 0.8)):
        place(f"planter-{i + 1:02d}", "planter", "furniture", (px - gameplay.HALF + 0.5, 0.0,
                                                                pz + dz), label="Jardinière")
    return out


# -------------------------------------------------------------------- assemble

async def assemble(factory: async_sessionmaker[AsyncSession], ctx: TaskContext) -> TaskOutcome:
    started = time.perf_counter()
    async with factory() as db:
        deps = await jobs.dependency_results(db, ctx)
        rows = (await db.execute(select(Task).where(Task.run_id == ctx.run_id))).scalars().all()
        jobs_by_key = {row.key: (row.inputs or {}).get("job") for row in rows}
        branch = await db.get(Branch, ctx.branch_id)
        revision = await journal.load_revision(db, ctx.tenant_id, branch.work_head)
        scene = journal.scene_from_manifest(
            revision.manifest, world_id=ctx.world_id, branch_id=ctx.branch_id,
            revision_id=revision.id, stable_revision_id=branch.stable_head, watermark=0)
        produced: dict[str, dict] = {}
        for key, result in deps.items():
            for asset_key, asset in (result.get("assets") or {}).items():
                produced[f"{key}/{asset_key}"] = asset
        binds = []
        previews = set()
        for item in produced.values():
            version = await catalogue.resolve(db, ctx.tenant_id, item["asset_ref"])
            if version is None:
                raise unprocessable("missing_asset", item["asset_ref"])
            descriptor = catalogue.descriptor(version)
            if scene["assets"].get(item["asset_ref"]) != descriptor:
                binds.append({"op": "asset.bind", "asset_ref": item["asset_ref"],
                              "asset": descriptor})
            for f in (version.manifest or {}).get("files", []):
                if f.get("role") == "preview":
                    previews.add(f["sha256"])
        # Catalogue previews readable by the studio for this world.
        await grant_world_blobs(db, ctx.tenant_id, ctx.world_id, previews)
        await db.commit()

    def asset(step: str, key: str) -> dict:
        return produced[f"{step}/{key}"]

    entities = {e["entity_id"]: e for e in scene["entities"]}
    upserts: list[dict] = []
    removes: list[str] = []
    for entity_id in ctx.inputs["buildings"]:
        item = asset(f"bldg-{entity_id}", "building")
        report = item["report"]
        entity = copy.deepcopy(entities[entity_id])
        x, _, z = entity["transform"]["position_m"]
        entity["asset_ref"] = item["asset_ref"]
        entity["transform"] = {"position_m": [x, 0.0, z],
                               "rotation_deg": [0.0, 0.0 if x < 0 else 180.0, 0.0],
                               "scale": [1.0, 1.0, 1.0]}
        components = entity.setdefault("components", {})
        job = jobs_by_key[f"bldg-{entity_id}"]
        components["collision"] = report["collision"]
        components["generator"] = {"script": "building", "asset_ref": item["asset_ref"]}
        components["style"] = job["params"]["style"]
        components["roof"] = job["params"]["roof"]
        components["door"] = report.get("door")
        upserts.append(entity)
        removes += [e["entity_id"] for e in entities.values()
                    if e.get("parent_id") == entity_id and "roof" in (e.get("components") or {})]
    for entity_id, step, key, label in (("terrain", "ground", "ground", "Terrain et place"),
                                        ("road-main", "ground", "street", "Rue principale")):
        if entity_id in entities:
            entity = copy.deepcopy(entities[entity_id])
            entity["asset_ref"] = asset(step, key)["asset_ref"]
            entity.setdefault("components", {})["collision"] = {"shape": "mesh"}
            entity["components"]["label"] = label
            upserts.append(entity)
    placeable = {k: asset("furniture", k) for k in FURNITURE}
    placeable.update({k: asset("vegetation", k) for k in SPECIES})
    placements = initial_placements(placeable)
    # Re-enrichment keeps the current layout: it was corrected by an earlier QA
    # (moved, swapped or removed items must not come back).
    already_placed = any("placement" in (e.get("components") or {}) for e in entities.values())
    if already_placed:
        placements = []
    upserts += placements
    sky = asset("sky", "sky")
    environment = copy.deepcopy(scene["environment"])
    environment["materials"] = {"library": asset("materials", "material-library")["asset_ref"]}
    environment["sky"] = {"asset_ref": sky["asset_ref"],
                          "sun_intensity": sky["report"]["sun"]["intensity"],
                          "environment_intensity": sky["report"]["environment_intensity"],
                          "horizon_rgb": sky["report"]["horizon_rgb"]}
    environment.setdefault("lighting", {"exposure": 1.0, "tone_mapping": "aces"})
    environment["calibration"] = {"asset_ref": asset("calibration", "calibration")["asset_ref"]}
    operations = binds + [{"op": "environment.set", "environment": environment}]
    operations += [{"op": "entity.remove", "entity_id": eid} for eid in sorted(set(removes))]
    operations += [{"op": "entity.upsert", "entity": e} for e in upserts]
    touched = sorted({e["entity_id"] for e in upserts} | set(removes))
    reused = sum(1 for item in produced.values() if item.get("reused"))
    return TaskOutcome(
        operations=operations,
        reason=(f"Monde détaillé : {len(ctx.inputs['buildings'])} bâtiments Blender, "
                f"{sum(1 for e in placements if e['components']['placement']['category'] == 'vegetation')} "
                f"arbres, {sum(1 for e in placements if e['components']['placement']['category'] == 'furniture')} "
                "éléments de mobilier, matériaux PBR et ciel physique"),
        playable=True, base_revision=revision.id,
        impact={"entities": touched, "chunks": [greybox.CHUNK], "aabb": None},
        result={"assets": len(produced), "reused_assets": reused, "bound": len(binds),
                "removed": sorted(set(removes)), "placed": [e["entity_id"] for e in placements],
                "external_cost": "0",
                "duration_ms": round((time.perf_counter() - started) * 1000, 1)})


HANDLERS = {"enrich.assemble": assemble}
