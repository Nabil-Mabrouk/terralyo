"""Visual QA (M5): real captures, deterministic rules, local fixes, best version.

Loop (bounded by WF_QA_MAX_ITERATIONS, planned by enrich.py):
  capture-k  a browser worker renders the work head in the real three.js
             runtime from four fixed cameras and uploads the JPEGs, with
             per-view image statistics and the renderer's own diagnostics
             (missing materials, console errors, draw calls);
  review-k   CPU rules on the captured revision (geometry from the catalogue
             reports + image statistics) -> issues with severity and the views
             that show them; each fixable issue becomes a local operation on
             the entities concerned (never a global regeneration).
The last review makes no new fix (it could not be verified): it compares the
scores of every captured iteration and, if an earlier one was better, reverts
the work head to it (`history.diff_operations`). Remaining issues are reported
as such — the result is the best measured version, not a claimed perfect one.

Scores: critical 10, major 4, minor 1 (lower is better; ties -> later).
"""

import copy
import math
import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.worldfactory import catalogue, history, journal
from app.domain.worldfactory.blobs import grant_world_blobs
from app.domain.worldfactory.edits import asset_bounds
from app.domain.worldfactory.errors import unprocessable
from app.domain.worldfactory.generators import gameplay
from app.domain.worldfactory.models import Branch, Revision, Task
from app.domain.worldfactory.runs import TaskContext, TaskOutcome

SEVERITY = {"critical": 10, "major": 4, "minor": 1, "info": 0}
SUPPORT_TOLERANCE_M = 0.01
CROWN_MARGIN_M = 0.3
DOOR_CLEAR_DEPTH_M = 1.5
DOOR_CLEAR_EXTRA_M = 0.4  # each side of the opening
MOVE_STEPS_M = (1.0, -1.0, 2.0, -2.0, 3.0, -3.0, 4.5, -4.5)
EXPOSURE_RANGE = (0.5, 2.0)
LUMA_RANGE = (0.16, 0.72)
TARGET_LUMA = 0.42
CLIPPED_MAX = 0.04
TRIANGLE_BUDGET = 1_500_000
MAX_STATS_VIEWS = 8


# ------------------------------------------------------------------ finalize

def _number(value, lo=-1e9, hi=1e9) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(min(hi, max(lo, value)))


def _clean_stats(stats: dict | None) -> dict:
    stats = stats if isinstance(stats, dict) else {}
    keys = ("mean_luma", "clipped_high", "clipped_low", "contrast", "sky_fraction")
    return {k: v for k in keys if (v := _number(stats.get(k), 0.0, 1.0)) is not None}


def _strings(values, limit=20, size=300) -> list[str]:
    return [str(v)[:size] for v in (values if isinstance(values, list) else [])][:limit]


async def finalize_capture(factory: async_sessionmaker[AsyncSession], ctx: TaskContext,
                           report: dict, uploaded: dict[str, dict], *, seconds: float,
                           versions: dict) -> TaskOutcome:
    """Record the uploaded views of a capture job (no publication, no revision)."""
    job = ctx.inputs["job"]
    wanted = {c["name"]: c for c in job["cameras"]}
    views = []
    for view in (report.get("views") or [])[:MAX_STATS_VIEWS]:
        name = view.get("name") if isinstance(view, dict) else None
        if name not in wanted:
            continue
        item = uploaded.get(str(view.get("file")))
        if item is None or item["media_type"] != "image/jpeg":
            raise unprocessable("missing_capture", f"view {name}: no uploaded JPEG")
        views.append({"name": name, "label": wanted[name]["label"], "sha256": item["sha256"],
                      "size_bytes": item["size_bytes"], "media_type": item["media_type"],
                      "stats": _clean_stats(view.get("stats"))})
    missing = sorted(set(wanted) - {v["name"] for v in views})
    if missing:
        raise unprocessable("missing_views", ", ".join(missing))
    revision_id = str(report.get("revision_id") or "")
    async with factory() as db:
        revision = await db.get(Revision, revision_id)
        if revision is None or revision.tenant_id != ctx.tenant_id \
                or revision.branch_id != ctx.branch_id:
            raise unprocessable("unknown_revision", "capture of an unknown revision")
        await grant_world_blobs(db, ctx.tenant_id, ctx.world_id, {v["sha256"] for v in views})
        await db.commit()
    renderer = report.get("renderer") if isinstance(report.get("renderer"), dict) else {}
    return TaskOutcome(result={
        # Not "revision_id": complete_task sets that key to the revision it commits.
        "iteration": job["iteration"], "captured_revision_id": revision_id, "views": views,
        "width": job["width"], "height": job["height"],
        "missing_materials": _strings(report.get("missing_materials")),
        "console_errors": _strings(report.get("console_errors"), 10),
        "renderer": {k: v for k in ("draw_calls", "triangles", "textures", "geometries")
                     if (v := _number(renderer.get(k), 0)) is not None}
        | {k: str(renderer[k])[:200] for k in ("gpu", "webgl") if k in renderer},
        "seconds": seconds, "versions": versions, "external_cost": "0"})


def finalize_perf(ctx: TaskContext, report: dict, *, seconds: float,
                  versions: dict) -> TaskOutcome:
    """Frame-time profile measured by the browser worker (AT-13)."""
    job = ctx.inputs["job"]
    passes = []
    for item in (report.get("passes") or [])[:10]:
        if not isinstance(item, dict):
            continue
        values = {k: _number(item.get(k), 0, 1e6) for k in
                  ("frames", "duration_s", "avg_fps", "p50_ms", "p95_ms", "p99_ms", "low1_fps",
                   "max_ms", "hidden_s")}
        if None in (values["frames"], values["avg_fps"], values["p95_ms"], values["low1_fps"]):
            continue
        passes.append({k: round(v, 2) for k, v in values.items() if v is not None})
    if not passes:
        raise unprocessable("no_perf_passes", "no valid measurement pass")
    target = job["target"]
    for p in passes:
        # A hidden or occluded window is throttled to ~1 frame/s by the browser:
        # that measures the window state, not the renderer -> pass excluded.
        p["valid"] = p.get("hidden_s", 0) < 1.0 and p.get("p50_ms", 0) < 900
    valid = [p for p in passes if p["valid"]]
    measured = valid or passes
    worst_avg = min(p["avg_fps"] for p in measured)
    worst_low = min(p["low1_fps"] for p in measured)
    worst_p95 = max(p["p95_ms"] for p in measured)
    profile = report.get("profile") if isinstance(report.get("profile"), dict) else {}
    viewport = [int(_number(v, 0, 10000) or 0) for v in (profile.get("viewport") or [])[:2]]
    loaded = _number(report.get("loaded_bytes"), 0, 1e12)
    met = bool(valid) and worst_avg >= target["fps"] and worst_low >= target["low_1pct_fps"]
    full_hd = viewport == [job["width"], job["height"]]
    complete = len(valid) == len(passes)
    return TaskOutcome(result={
        "target": target, "passes": passes,
        "summary": {"avg_fps_min": round(worst_avg, 1), "low1_fps_min": round(worst_low, 1),
                    "p95_ms_max": round(worst_p95, 2),
                    "loaded_mb": round(loaded / 1e6, 2) if loaded is not None else None},
        "met": met and full_hd and complete,
        "valid_passes": len(valid),
        "verdict": ("mesure invalide : fenêtre masquée (rendu bridé par le navigateur)"
                    if not valid else
                    ("cible atteinte" if met and full_hd else
                     "cible atteinte hors 1080p" if met else
                     "cible non atteinte sur ce matériel")
                    + ("" if complete else
                       f" (mesure partielle : {len(valid)}/{len(passes)} passes valides)")),
        "profile": {"viewport": viewport,
                    **{k: str(profile[k])[:200] for k in
                       ("gpu", "browser", "platform", "cpu_threads", "memory_gb", "device_pixel_ratio")
                       if k in profile}},
        "seconds": seconds, "versions": versions, "external_cost": "0"})


# -------------------------------------------------------------------- geometry

def _yaw_box(entity: dict, box: dict, matrices: dict) -> tuple[list, list]:
    c, s = box["center"], box["size"]
    lo = [c[i] - s[i] / 2 for i in range(3)]
    hi = [c[i] + s[i] / 2 for i in range(3)]
    return gameplay._aabb(matrices[entity["entity_id"]], lo, hi)


def _overlap(a: tuple[list, list], b: tuple[list, list], margin: float = 0.0,
             axes=(0, 1, 2)) -> bool:
    return all(a[0][i] < b[1][i] + margin and a[1][i] > b[0][i] - margin for i in axes)


def _project(camera: dict, point: list[float], aspect: float) -> bool:
    """Is a world point inside a camera's view frustum (up to 90 m)?"""
    p, t = camera["position"], camera["target"]
    f = [t[i] - p[i] for i in range(3)]
    n = math.sqrt(sum(v * v for v in f)) or 1.0
    f = [v / n for v in f]
    r = [-f[2], 0.0, f[0]]
    rn = math.sqrt(r[0] ** 2 + r[2] ** 2) or 1.0
    r = [v / rn for v in r]
    u = [r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]]
    d = [point[i] - p[i] for i in range(3)]
    depth = sum(d[i] * f[i] for i in range(3))
    if depth <= 0.3 or depth > 90.0:
        return False
    half_v = math.tan(math.radians(camera.get("fov", 60)) / 2)
    x = sum(d[i] * r[i] for i in range(3)) / depth
    y = sum(d[i] * u[i] for i in range(3)) / depth
    return abs(y) <= half_v and abs(x) <= half_v * aspect


class World:
    """Captured revision + catalogue reports, as needed by the rules."""

    def __init__(self, scene: dict, bounds: dict, reports: dict[str, dict], cameras: list[dict],
                 aspect: float):
        self.scene = scene
        self.entities = {e["entity_id"]: e for e in scene["entities"]}
        self.bounds = bounds
        self.reports = reports
        self.cameras = cameras
        self.aspect = aspect
        self.matrices = gameplay.world_matrices(self.entities)

    def report(self, entity: dict) -> dict:
        return self.reports.get(entity["asset_ref"], {})

    def placed(self) -> list[dict]:
        return [e for e in self.entities.values()
                if "placement" in (e.get("components") or {})]

    def buildings(self) -> list[dict]:
        return [e for e in self.entities.values()
                if (e.get("components") or {}).get("generator", {}).get("script") == "building"]

    def views_of(self, point: list[float]) -> list[str]:
        return [c["name"] for c in self.cameras if _project(c, point, self.aspect)]

    def footprint(self, entity: dict) -> tuple[list, list] | None:
        collision = (entity.get("components") or {}).get("collision") or {}
        if collision.get("shape") == "box":
            return _yaw_box(entity, collision, self.matrices)
        if collision.get("shape") == "boxes":
            boxes = [_yaw_box(entity, b, self.matrices) for b in collision.get("boxes") or []]
            if boxes:
                return ([min(b[0][i] for b in boxes) for i in range(3)],
                        [max(b[1][i] for b in boxes) for i in range(3)])
        return None

    def crown(self, entity: dict, asset_ref: str | None = None,
              position: list[float] | None = None) -> tuple[list, list] | None:
        report = self.reports.get(asset_ref or entity["asset_ref"], {})
        crown = report.get("crown_m")
        if not crown:
            return None
        x, y, z = position or entity["transform"]["position_m"]
        return ([crown["min"][0] + x, crown["min"][1] + y, crown["min"][2] + z],
                [crown["max"][0] + x, crown["max"][1] + y, crown["max"][2] + z])

    def support_top(self, x: float, z: float) -> float:
        top = 0.0
        for entity in self.entities.values():
            surfaces = self.report(entity).get("support_surfaces")
            if not surfaces:
                continue
            ox, oy, oz = entity["transform"]["position_m"]
            for s in surfaces:
                if s["min"][0] + ox <= x <= s["max"][0] + ox \
                        and s["min"][2] + oz <= z <= s["max"][2] + oz:
                    top = max(top, s["top_m"] + oy)
        return top

    def door_zones(self) -> list[tuple[str, tuple[list, list]]]:
        """Keep-clear boxes in front of every door (building doors + the café)."""
        zones = []
        for b in self.buildings():
            door = (b.get("components") or {}).get("door") or self.report(b).get("door")
            if not door or "center" not in door:
                continue
            m = self.matrices[b["entity_id"]]
            cx, cy, cz = door["center"]
            nx, _, nz = door["normal"]
            half = door["width_m"] / 2 + DOOR_CLEAR_EXTRA_M
            ux, uz = -nz, nx
            pts = []
            for depth in (0.0, DOOR_CLEAR_DEPTH_M):
                for side in (-half, half):
                    lx, lz = cx + nx * depth + ux * side, cz + nz * depth + uz * side
                    pts.append([m[0][0] * lx + m[0][2] * lz + m[0][3],
                                m[2][0] * lx + m[2][2] * lz + m[2][3]])
            zones.append((b["entity_id"], ([min(p[0] for p in pts), 0.0, min(p[1] for p in pts)],
                                           [max(p[0] for p in pts), 2.4,
                                            max(p[1] for p in pts)])))
        cafe = self.entities.get("cafe-door")
        if cafe is not None:
            x, _, z = cafe["transform"]["position_m"]
            w = gameplay.DOOR_WIDTH
            zones.append(("cafe-door", ([x - DOOR_CLEAR_DEPTH_M - 0.3, 0.0, z - 0.3],
                                        [x + 0.1, 2.4, z + w + 0.3])))
        return zones


# ---------------------------------------------------------------------- rules

def _issue(rule: str, severity: str, message: str, *, entity_id: str | None = None,
           point: list[float] | None = None, world: World | None = None,
           detail: dict | None = None) -> dict:
    issue = {"rule": rule, "severity": severity, "message": message, "entity_id": entity_id,
             "detail": detail or {}}
    if point is not None and world is not None:
        issue["position_m"] = [round(v, 2) for v in point]
        issue["views"] = world.views_of(point)
    return issue


def rule_support(world: World) -> list[dict]:
    issues = []
    for e in world.placed():
        x, y, z = e["transform"]["position_m"]
        top = world.support_top(x, z)
        if abs(y - top) > SUPPORT_TOLERANCE_M:
            sunk = y < top
            issues.append(_issue(
                "support_height", "major",
                f"{e['components'].get('label', e['entity_id'])} "
                f"{'enfoncé' if sunk else 'flottant'} de {abs(y - top) * 100:.0f} cm",
                entity_id=e["entity_id"], point=[x, top + 0.5, z], world=world,
                detail={"y": y, "support_top": round(top, 3),
                        "fix": {"kind": "set_height", "y": round(top, 3)}}))
    return issues


def _solids(world: World, exclude: set[str]) -> list[tuple[str, tuple[list, list]]]:
    out = []
    for e in world.entities.values():
        if e["entity_id"] in exclude or "placement" in (e.get("components") or {}):
            continue
        if e["entity_id"] in ("terrain", "road-main") or e.get("parent_id"):
            continue
        fp = world.footprint(e)
        if fp is not None:
            out.append((e["entity_id"], fp))
    return out


def _crown_hits(world: World, crown: tuple[list, list] | None) -> list[str]:
    if crown is None:
        return []
    return [b["entity_id"] for b in world.buildings()
            if (fp := world.footprint(b)) is not None and _overlap(crown, fp, CROWN_MARGIN_M)]


def rule_crowns(world: World, small_ref: str | None) -> list[dict]:
    issues = []
    for e in world.placed():
        if e["components"]["placement"]["category"] != "vegetation":
            continue
        hits = _crown_hits(world, world.crown(e))
        if not hits:
            continue
        x, y, z = e["transform"]["position_m"]
        fix = None
        if small_ref and e["asset_ref"] != small_ref \
                and not _crown_hits(world, world.crown(e, small_ref)):
            fix = {"kind": "swap", "asset_ref": small_ref, "species": "small-tree"}
        else:
            for ref in ([e["asset_ref"]] + ([small_ref] if small_ref else [])):
                for dz in MOVE_STEPS_M:
                    pos = [x, y, z + dz]
                    if not _crown_hits(world, world.crown(e, ref, pos)):
                        fix = {"kind": "move", "position_m": [round(v, 3) for v in pos],
                               **({"asset_ref": ref} if ref != e["asset_ref"] else {})}
                        break
                if fix:
                    break
        issues.append(_issue(
            "crown_clearance", "major",
            f"houppier de {e['entity_id']} dans la façade de {', '.join(hits)}",
            entity_id=e["entity_id"], point=[x, y + 5.0, z], world=world,
            detail={"buildings": hits, "fix": fix or {"kind": "remove"}}))
    return issues


def _free_spot(world: World, e: dict, blockers: list[tuple[str, tuple[list, list]]],
               zones: list[tuple[str, tuple[list, list]]]) -> list[float] | None:
    x, y, z = e["transform"]["position_m"]
    for dz in MOVE_STEPS_M:
        moved = copy.deepcopy(e)
        moved["transform"]["position_m"] = [x, y, z + dz]
        world.matrices[e["entity_id"]] = gameplay._matrix(moved["transform"])
        fp = world.footprint(moved)
        world.matrices[e["entity_id"]] = gameplay._matrix(e["transform"])
        if fp is None:
            continue
        if any(_overlap(fp, b, 0.05, (0, 2)) for _, b in blockers) \
                or any(_overlap(fp, zone, 0.0, (0, 2)) for _, zone in zones):
            continue
        return [round(x, 3), round(y, 3), round(z + dz, 3)]
    return None


def rule_clearance(world: World) -> list[dict]:
    """Door zones kept clear; placed items do not intersect solids or each other."""
    issues = []
    zones = world.door_zones()
    placed = world.placed()
    taken: list[tuple[str, tuple[list, list]]] = []
    for e in sorted(placed, key=lambda e: e["entity_id"]):
        fp = world.footprint(e)
        if fp is None:
            continue
        x, y, z = e["transform"]["position_m"]
        label = e["components"].get("label", e["entity_id"])
        blocked_doors = [zid for zid, zone in zones if _overlap(fp, zone, 0.0, (0, 2))]
        solids = _solids(world, {e["entity_id"]})
        hit = [sid for sid, s in solids + taken if _overlap(fp, s, 0.0, (0, 2))]
        if blocked_doors or hit:
            spot = _free_spot(world, e, solids + taken, zones)
            critical = bool(blocked_doors)
            issues.append(_issue(
                "door_clearance" if critical else "overlap",
                "critical" if critical else "major",
                (f"{label} devant la porte de {', '.join(blocked_doors)}" if critical
                 else f"{label} en collision avec {', '.join(sorted(set(hit))[:3])}"),
                entity_id=e["entity_id"], point=[x, y + 0.8, z], world=world,
                detail={"doors": blocked_doors, "hits": sorted(set(hit)),
                        "fix": ({"kind": "move", "position_m": spot} if spot
                                else {"kind": "remove"})}))
            if spot:
                moved = copy.deepcopy(e)
                moved["transform"]["position_m"] = spot
                world.matrices[e["entity_id"]] = gameplay._matrix(moved["transform"])
                fp = world.footprint(moved)
                world.matrices[e["entity_id"]] = gameplay._matrix(e["transform"])
            else:
                continue
        taken.append((e["entity_id"], fp))
    return issues


def rule_image(world: World, capture: dict, exposure: float) -> list[dict]:
    issues = []
    lumas = [v["stats"]["mean_luma"] for v in capture["views"] if "mean_luma" in v["stats"]]
    clipped = [v for v in capture["views"] if v["stats"].get("clipped_high", 0) > CLIPPED_MAX]
    if lumas:
        mean = sum(lumas) / len(lumas)
        if not LUMA_RANGE[0] <= mean <= LUMA_RANGE[1] or len(clipped) >= 2:
            target = TARGET_LUMA / max(mean, 0.02)
            if len(clipped) >= 2:
                target = min(target, 0.85)
            new = round(min(EXPOSURE_RANGE[1], max(EXPOSURE_RANGE[0],
                                                   exposure * target ** 0.8)), 3)
            issues.append(_issue(
                "exposure", "minor",
                f"exposition {'faible' if mean < LUMA_RANGE[0] else 'forte'} "
                f"(luminance moyenne {mean:.2f}, {len(clipped)} vue(s) saturée(s))",
                detail={"mean_luma": round(mean, 3), "exposure": exposure,
                        "fix": ({"kind": "exposure", "exposure": new}
                                if abs(new - exposure) > 0.01 else None)}))
        for v in capture["views"]:
            if v["stats"].get("clipped_low", 0) > 0.35:
                issues.append(_issue("dark_view", "minor",
                                     f"vue {v['name']} : {v['stats']['clipped_low'] * 100:.0f} % "
                                     "de pixels noirs", detail={"view": v["name"]}))
    for name in capture.get("missing_materials", []):
        issues.append(_issue("missing_material", "critical",
                             f"matériau absent de la bibliothèque : {name}",
                             detail={"material": name}))
    for error in capture.get("console_errors", []):
        issues.append(_issue("render_error", "critical", f"erreur de rendu : {error}",
                             detail={}))
    triangles = (capture.get("renderer") or {}).get("triangles")
    if triangles and triangles > TRIANGLE_BUDGET:
        issues.append(_issue("triangle_budget", "major",
                             f"{int(triangles):,} triangles dessinés (budget "
                             f"{TRIANGLE_BUDGET:,})".replace(",", " "),
                             detail={"triangles": triangles}))
    return issues


def evaluate(world: World, capture: dict, small_ref: str | None) -> list[dict]:
    exposure = float(((world.scene["environment"].get("lighting") or {}).get("exposure")) or 1.0)
    issues = (rule_support(world) + rule_crowns(world, small_ref) + rule_clearance(world)
              + rule_image(world, capture, exposure))
    return issues


def score(issues: list[dict]) -> int:
    return sum(SEVERITY[i["severity"]] for i in issues)


def fix_operations(world: World, issues: list[dict]) -> tuple[list[dict], list[dict]]:
    """One local operation per entity (fixes on the same entity are merged)."""
    updated: dict[str, dict] = {}
    removed: set[str] = set()
    environment = None
    applied = []
    for issue in issues:
        fix = issue["detail"].get("fix")
        if not fix:
            continue
        if fix["kind"] == "exposure":
            environment = copy.deepcopy(world.scene["environment"])
            environment.setdefault("lighting", {})["exposure"] = fix["exposure"]
            applied.append({"rule": issue["rule"], "fix": fix})
            continue
        entity_id = issue["entity_id"]
        if entity_id in removed:
            continue
        if fix["kind"] == "remove":
            removed.add(entity_id)
            updated.pop(entity_id, None)
            applied.append({"rule": issue["rule"], "entity_id": entity_id, "fix": fix})
            continue
        entity = updated.get(entity_id) or copy.deepcopy(world.entities[entity_id])
        position = entity["transform"]["position_m"]
        if fix["kind"] == "set_height":
            position[1] = fix["y"]
        if fix["kind"] == "move":
            position[0], position[2] = fix["position_m"][0], fix["position_m"][2]
        if fix.get("asset_ref"):
            entity["asset_ref"] = fix["asset_ref"]
            report = world.reports.get(fix["asset_ref"], {})
            if report.get("collision"):
                entity["components"]["collision"] = report["collision"]
            if fix.get("species"):
                entity["components"]["placement"]["kind"] = fix["species"]
                entity["components"]["label"] = "Arbre (petit)"
        if fix["kind"] in ("move", "swap"):  # keep on its support after a move
            position[1] = round(world.support_top(position[0], position[2]), 3)
        entity["components"]["placement"]["qa"] = {"rule": issue["rule"], "fix": fix["kind"]}
        updated[entity_id] = entity
        applied.append({"rule": issue["rule"], "entity_id": entity_id, "fix": fix})
    operations = []
    if environment is not None:
        operations.append({"op": "environment.set", "environment": environment})
    operations += [{"op": "entity.remove", "entity_id": e} for e in sorted(removed)]
    operations += [{"op": "entity.upsert", "entity": e} for _, e in sorted(updated.items())]
    return operations, applied


# --------------------------------------------------------------------- review

async def _load_world(db: AsyncSession, ctx: TaskContext, revision: Revision,
                      cameras: list[dict], aspect: float) -> World:
    branch = await db.get(Branch, ctx.branch_id)
    scene = journal.scene_from_manifest(
        revision.manifest, world_id=ctx.world_id, branch_id=ctx.branch_id,
        revision_id=revision.id, stable_revision_id=branch.stable_head, watermark=0)
    bounds = await asset_bounds(db, ctx.tenant_id, scene)
    reports = {}
    for ref in scene["assets"]:
        if not catalogue.REF_RE.match(ref):
            continue
        version = await catalogue.resolve(db, ctx.tenant_id, ref)
        if version is not None:
            reports[ref] = (version.manifest or {}).get("report") or {}
    return World(scene, bounds, reports, cameras, aspect)


async def review(factory: async_sessionmaker[AsyncSession], ctx: TaskContext) -> TaskOutcome:
    started = time.perf_counter()
    k = int(ctx.inputs["iteration"])
    final = bool(ctx.inputs.get("final"))
    async with factory() as db:
        rows = (await db.execute(select(Task).where(Task.run_id == ctx.run_id))).scalars().all()
        by_key = {row.key: row for row in rows}
        capture_task = by_key[f"capture-{k}"]
        capture = capture_task.result or {}
        job = capture_task.inputs["job"]
        revision = await journal.load_revision(db, ctx.tenant_id, capture["captured_revision_id"])
        branch = await db.get(Branch, ctx.branch_id)
        head = await journal.load_revision(db, ctx.tenant_id, branch.work_head)
        world = await _load_world(db, ctx, revision, job["cameras"],
                                  job["width"] / job["height"])
        small_ref = next((ref for ref, r in world.reports.items()
                          if ref.startswith("small-tree-") and "crown_m" in r), None)
        earlier = []
        earlier_issues: dict[int, list] = {}
        for i in range(1, k):
            r = by_key.get(f"review-{i}")
            if r is not None and r.result:
                earlier.append({"iteration": i, "revision_id": r.result["captured_revision_id"],
                                "score": r.result["score"],
                                "issues": len(r.result["issues"])})
                earlier_issues[i] = r.result["issues"]
        best_manifest = None
        issues = evaluate(world, capture, small_ref)
        current = {"iteration": k, "revision_id": revision.id, "score": score(issues),
                   "issues": len(issues)}
        history_rows = earlier + [current]
        best = min(history_rows, key=lambda h: (h["score"], -h["iteration"]))
        if final and best["revision_id"] != head.id:
            best_manifest = (await journal.load_revision(db, ctx.tenant_id,
                                                         best["revision_id"])).manifest
    by_rule: dict[str, int] = {}
    for issue in issues:
        by_rule[issue["rule"]] = by_rule.get(issue["rule"], 0) + 1
    result = {"iteration": k, "final": final, "captured_revision_id": revision.id,
              "score": current["score"], "issues": issues, "by_rule": by_rule,
              "views": capture["views"], "renderer": capture.get("renderer", {}),
              "history": history_rows, "external_cost": "0"}
    if head.id != revision.id and not final:
        # Someone edited the branch since the capture: never fix a stale view.
        result["skipped"] = "work head moved since the capture"
        return TaskOutcome(result=result)
    if final:
        result["best"] = best
        # What the kept version still has (reported, not hidden).
        result["remaining_issues"] = issues if best["iteration"] == k \
            else earlier_issues.get(best["iteration"], [])
        result["duration_ms"] = round((time.perf_counter() - started) * 1000, 1)
        if best_manifest is None:
            result["kept"] = "current"
            return TaskOutcome(result=result)
        operations = history.diff_operations(head.manifest, best_manifest)
        result["kept"] = f"iteration {best['iteration']}"
        if not operations:
            return TaskOutcome(result=result)
        return TaskOutcome(
            operations=operations, playable=True, base_revision=head.id,
            reason=(f"QA : retour à la meilleure itération ({best['iteration']}, "
                    f"score {best['score']})"),
            impact={"entities": sorted({op.get("entity_id") or op.get("entity", {})
                                        .get("entity_id") for op in operations
                                        if op["op"].startswith("entity.")}),
                    "chunks": [gameplay.CHUNK], "aabb": None},
            result=result)
    operations, applied = fix_operations(world, issues)
    result["fixes"] = applied
    result["duration_ms"] = round((time.perf_counter() - started) * 1000, 1)
    if not operations:
        return TaskOutcome(result=result)
    touched = sorted({a["entity_id"] for a in applied if a.get("entity_id")})
    return TaskOutcome(
        operations=operations, playable=True, base_revision=head.id,
        reason=f"QA {k} : {len(applied)} correction(s) locale(s) — "
               + ", ".join(f"{n} {r}" for r, n in sorted(by_rule.items())),
        impact={"entities": touched, "chunks": [gameplay.CHUNK], "aabb": None},
        result=result)


HANDLERS = {"qa.review": review}


async def run_qa(db: AsyncSession, tenant_id: str, run_id: str) -> dict:
    """QA panel data for a run: iterations, issues, fixes, before/after, perf."""
    rows = (await db.execute(select(Task).where(Task.run_id == run_id, Task.tenant_id == tenant_id)
                             .order_by(Task.position))).scalars().all()
    iterations = []
    perf = None
    for row in rows:
        if row.handler == "qa.review" and row.result:
            r = row.result
            iterations.append({"iteration": r["iteration"], "final": r["final"],
                               "revision_id": r["captured_revision_id"], "score": r["score"],
                               "issues": r["issues"], "by_rule": r["by_rule"],
                               "fixes": r.get("fixes", []), "views": r["views"],
                               "kept": r.get("kept"), "best": r.get("best"),
                               "skipped": r.get("skipped")})
        if row.handler == "qa.perf" and row.result:
            perf = row.result
    return {"run_id": run_id, "iterations": iterations, "perf": perf,
            "status": {row.key: row.status for row in rows
                       if row.handler in ("qa.capture", "qa.review", "qa.perf")}}
