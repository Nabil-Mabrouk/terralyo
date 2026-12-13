"""Deterministic gameplay layer for the greybox block (M4).

Adds what the play mode needs, as canonical data (never derived silently by
the client):
- a café pavilion with a real door opening, a table, a hinged door leaf;
- a lantern to pick up, a fountain whose sound can be switched (activate);
- one spawn point with the play bounds;
- an explicit `collision` component on every mesh entity.

`validate_scene` is the structural gate run before `stable_head` moves: spawn
on the ground and clear of every solid collider, interactions well formed,
no mesh entity without a collision policy. Real physics (no wall crossing,
door blocking then letting through) is verified in the browser (AT-09).
"""

import math
from dataclasses import dataclass

from app.domain.worldfactory.generators.glb import Material, MeshBuilder

GENERATOR_ID = "terralyo.gameplay"
GENERATOR_VERSION = "1.0.0"
CHUNK = "central"

CREAM = Material((0.86, 0.80, 0.68, 1.0), roughness=0.9, name="render-cream")
SLATE = Material((0.30, 0.32, 0.35, 1.0), roughness=0.7, name="roof-slate")
FLOOR = Material((0.50, 0.40, 0.32, 1.0), roughness=0.8, name="floor-tiles")
WOOD = Material((0.45, 0.30, 0.18, 1.0), roughness=0.75, name="wood")
STONE = Material((0.58, 0.58, 0.55, 1.0), roughness=0.95, name="stone")
WATER = Material((0.32, 0.52, 0.62, 1.0), roughness=0.2, name="water")
BRASS = Material((0.95, 0.76, 0.32, 1.0), roughness=0.35, metallic=0.6, name="lantern-brass")
TEAL = Material((0.47, 0.79, 0.71, 1.0), roughness=0.6, name="spawn-marker")

PAVILION_POS = (31.0, 0.0, 0.0)
FOUNTAIN_POS = (23.5, 0.0, 0.0)
SPAWN_POS = (0.0, 0.0, 38.0)
BOUNDS = {"min": [-50.0, -20.0, -50.0], "max": [50.0, 60.0, 50.0]}
DOOR_WIDTH = 1.2
DOOR_HEIGHT = 2.2
WALL = 0.2
HALF = 3.5  # pavilion half width (7 × 7 m)
HEIGHT = 3.2

# Capsule used by the client (keep in sync with runtime/playRuntime.ts).
PLAYER_RADIUS = 0.35
PLAYER_HEIGHT = 1.8
STEP_M = 0.35

SETUP_STEP = ("gameplay.setup", "Jouabilité : colliders, porte, objet, fontaine, spawn", 2)
VALIDATE_STEP = ("play.validate", "Validation jouable et promotion stable", 1)

SUPPORTED_INTERACTIONS = ("door", "pickup", "toggle_audio")
SUPPORTED_SHAPES = ("box", "boxes", "mesh", "none")


@dataclass(frozen=True)
class Part:
    name: str
    center: tuple[float, float, float]
    size: tuple[float, float, float]
    material: Material
    solid: bool = True


def _pavilion_parts() -> list[Part]:
    wall_x = -(HALF - WALL / 2)  # door wall (west, facing the road)
    side = (HALF - DOOR_WIDTH / 2)  # wall length on each side of the opening
    return [
        Part("wall-east", (HALF - WALL / 2, HEIGHT / 2, 0.0), (WALL, HEIGHT, 2 * HALF), CREAM),
        Part("wall-north", (0.0, HEIGHT / 2, -(HALF - WALL / 2)), (2 * HALF, HEIGHT, WALL), CREAM),
        Part("wall-south", (0.0, HEIGHT / 2, HALF - WALL / 2), (2 * HALF, HEIGHT, WALL), CREAM),
        Part("wall-west-n", (wall_x, HEIGHT / 2, -(DOOR_WIDTH / 2 + side / 2)),
             (WALL, HEIGHT, side), CREAM),
        Part("wall-west-s", (wall_x, HEIGHT / 2, DOOR_WIDTH / 2 + side / 2),
             (WALL, HEIGHT, side), CREAM),
        Part("lintel", (wall_x, (HEIGHT + DOOR_HEIGHT) / 2, 0.0),
             (WALL, HEIGHT - DOOR_HEIGHT, DOOR_WIDTH), CREAM),
        Part("roof", (0.0, HEIGHT + 0.1, 0.0), (2 * HALF + 0.6, 0.2, 2 * HALF + 0.6), SLATE),
        Part("floor", (0.0, 0.025, 0.0), (2 * HALF - 2 * WALL, 0.05, 2 * HALF - 2 * WALL), FLOOR),
        Part("table", (1.8, 0.375, 0.0), (1.0, 0.75, 1.4), WOOD),
    ]


def _fountain_parts() -> list[Part]:
    return [
        Part("basin", (0.0, 0.25, 0.0), (2.4, 0.5, 2.4), STONE),
        Part("water", (0.0, 0.46, 0.0), (2.1, 0.05, 2.1), WATER, solid=False),
        Part("column", (0.0, 0.85, 0.0), (0.35, 0.7, 0.35), STONE),
        Part("bowl", (0.0, 1.25, 0.0), (0.9, 0.12, 0.9), STONE),
    ]


DOOR_LEAF = Part("leaf", (0.0, DOOR_HEIGHT / 2, DOOR_WIDTH / 2), (0.06, DOOR_HEIGHT, DOOR_WIDTH - 0.04),
                 WOOD)


def _glb(parts: list[Part]) -> bytes:
    builder = MeshBuilder()
    for part in parts:
        builder.add_box(part.center, part.size, part.material, part.name)
    return builder.to_glb()


def pavilion_glb() -> bytes:
    return _glb(_pavilion_parts())


def fountain_glb() -> bytes:
    return _glb(_fountain_parts())


def door_glb() -> bytes:
    # Hinge on the local origin: the leaf spans +Z, so a +90° yaw swings it
    # towards +X (into the pavilion).
    return _glb([DOOR_LEAF, Part("handle", (0.07, 1.0, DOOR_WIDTH - 0.15), (0.06, 0.06, 0.12), BRASS)])


def lantern_glb() -> bytes:
    return _glb([
        Part("base", (0.0, 0.02, 0.0), (0.24, 0.04, 0.24), WOOD),
        Part("glass", (0.0, 0.18, 0.0), (0.18, 0.28, 0.18), BRASS),
        Part("cap", (0.0, 0.34, 0.0), (0.24, 0.04, 0.24), WOOD),
    ])


def spawn_glb() -> bytes:
    return _glb([
        Part("pad", (0.0, 0.01, 0.0), (0.9, 0.02, 0.9), TEAL),
        Part("arrow", (0.0, 0.025, -0.65), (0.16, 0.02, 0.5), TEAL),
    ])


def ref(name: str) -> str:
    return f"{name}@{GENERATOR_VERSION}"


def _boxes(parts: list[Part]) -> list[dict]:
    return [{"center": list(p.center), "size": list(p.size)} for p in parts if p.solid]


ASSETS = {
    ref("pavilion-cafe"): (pavilion_glb, "architecture/pavilion", ("pavilion", "cafe", "interior")),
    ref("door-leaf"): (door_glb, "architecture/door", ("door", "hinged")),
    ref("lantern"): (lantern_glb, "props/lantern", ("prop", "pickup")),
    ref("fountain"): (fountain_glb, "street-furniture/fountain", ("fountain", "water")),
    ref("spawn-marker"): (spawn_glb, "gameplay/spawn", ("spawn", "marker")),
}


def _entity(entity_id: str, asset_ref: str, position, *, rotation=(0.0, 0.0, 0.0),
            components: dict, initial_state: dict | None = None) -> dict:
    return {
        "entity_id": entity_id,
        "parent_id": None,
        "asset_ref": asset_ref,
        "transform": {"position_m": [round(v, 4) for v in position],
                      "rotation_deg": list(rotation), "scale": [1.0, 1.0, 1.0]},
        "overrides": {},
        "components": components,
        "initial_state": initial_state or {},
        "chunk_id": CHUNK,
    }


def gameplay_entities(audio_ref: str) -> list[dict]:
    px, py, pz = PAVILION_POS
    door_pos = (px - (HALF - WALL / 2), py, pz - DOOR_WIDTH / 2)
    return [
        _entity("cafe-pavilion", ref("pavilion-cafe"), PAVILION_POS, components={
            "label": "Café (pavillon)",
            "collision": {"shape": "boxes", "boxes": _boxes(_pavilion_parts())},
        }),
        _entity("cafe-door", ref("door-leaf"), door_pos, components={
            "label": "Porte du café",
            "collision": {"shape": "box", "center": list(DOOR_LEAF.center),
                          "size": list(DOOR_LEAF.size), "body": "kinematic"},
            "interaction": {"kind": "door", "prompt_open": "Ouvrir la porte",
                            "prompt_close": "Fermer la porte", "open_deg": 90.0,
                            "range_m": 2.5},
        }, initial_state={"open": False}),
        _entity("cafe-lantern", ref("lantern"), (px + 1.8, 0.75, pz + 0.2), components={
            "label": "Lanterne",
            "collision": {"shape": "none"},
            "interaction": {"kind": "pickup", "item": "lanterne", "prompt": "Prendre la lanterne",
                            "range_m": 2.5},
        }, initial_state={"taken": False}),
        _entity("square-fountain", ref("fountain"), FOUNTAIN_POS, components={
            "label": "Fontaine de la place",
            "collision": {"shape": "boxes", "boxes": _boxes(_fountain_parts())},
            "audio": {"asset_ref": audio_ref, "kind": "fountain", "label": "Fontaine",
                      "gain": 0.8, "loop": True, "radius_m": 25.0},
            "interaction": {"kind": "toggle_audio", "prompt_on": "Relancer la fontaine",
                            "prompt_off": "Couper la fontaine", "range_m": 3.0},
        }, initial_state={"audio_on": True}),
        _entity("spawn-point", ref("spawn-marker"), SPAWN_POS, components={
            "label": "Point d'apparition",
            "collision": {"shape": "none"},
            "spawn": {"yaw_deg": 0.0},
            "play": {"hidden": True, "bounds_m": BOUNDS},
        }),
    ]


def collision_for(entity: dict) -> dict:
    """Collision policy for an existing entity that has none."""
    components = entity.get("components") or {}
    if "dimensions_m" in components:  # greybox volume: unit box, scaled by the transform
        return {"shape": "box", "center": [0.0, 0.5, 0.0], "size": [1.0, 1.0, 1.0]}
    return {"shape": "mesh"}


# ------------------------------------------------------------------ geometry

def _matrix(transform: dict) -> list[list[float]]:
    """4×4 TRS matrix, Euler XYZ in degrees (three.js order: R = Rx·Ry·Rz)."""
    rx, ry, rz = (math.radians(a) for a in transform["rotation_deg"])
    cx, sx, cy, sy, cz, sz = (math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry),
                              math.cos(rz), math.sin(rz))
    r = [
        [cy * cz, -cy * sz, sy],
        [cx * sz + sx * sy * cz, cx * cz - sx * sy * sz, -sx * cy],
        [sx * sz - cx * sy * cz, sx * cz + cx * sy * sz, cx * cy],
    ]
    s = transform["scale"]
    t = transform["position_m"]
    return [[r[i][0] * s[0], r[i][1] * s[1], r[i][2] * s[2], t[i]] for i in range(3)] + \
        [[0.0, 0.0, 0.0, 1.0]]


def _mul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def world_matrices(entities: dict[str, dict]) -> dict[str, list[list[float]]]:
    cache: dict[str, list[list[float]]] = {}

    def resolve(entity_id: str, depth: int = 0) -> list[list[float]]:
        if entity_id in cache:
            return cache[entity_id]
        entity = entities[entity_id]
        local = _matrix(entity["transform"])
        parent = entity.get("parent_id")
        result = _mul(resolve(parent, depth + 1), local) if parent in entities and depth < 32 \
            else local
        cache[entity_id] = result
        return result

    for entity_id in entities:
        resolve(entity_id)
    return cache


def _aabb(matrix: list[list[float]], lo: list[float], hi: list[float]) -> tuple[list, list]:
    xs, ys, zs = [], [], []
    for x in (lo[0], hi[0]):
        for y in (lo[1], hi[1]):
            for z in (lo[2], hi[2]):
                xs.append(matrix[0][0] * x + matrix[0][1] * y + matrix[0][2] * z + matrix[0][3])
                ys.append(matrix[1][0] * x + matrix[1][1] * y + matrix[1][2] * z + matrix[1][3])
                zs.append(matrix[2][0] * x + matrix[2][1] * y + matrix[2][2] * z + matrix[2][3])
    return [min(xs), min(ys), min(zs)], [max(xs), max(ys), max(zs)]


def solid_aabbs(scene: dict, bounds: dict[str, list[list[float]]]) -> list[tuple[str, list, list]]:
    """World AABB of every solid collider (conservative for meshes)."""
    entities = {e["entity_id"]: e for e in scene["entities"]}
    matrices = world_matrices(entities)
    out = []
    for entity_id, entity in entities.items():
        collision = (entity.get("components") or {}).get("collision") or {}
        shape = collision.get("shape")
        boxes = []
        if shape == "box":
            boxes = [collision]
        elif shape == "boxes":
            boxes = collision.get("boxes") or []
        elif shape == "mesh" and entity["asset_ref"] in bounds:
            lo, hi = bounds[entity["asset_ref"]]
            out.append((entity_id, *_aabb(matrices[entity_id], lo, hi)))
        for box in boxes:
            c, s = box["center"], box["size"]
            lo = [c[i] - s[i] / 2 for i in range(3)]
            hi = [c[i] + s[i] / 2 for i in range(3)]
            out.append((entity_id, *_aabb(matrices[entity_id], lo, hi)))
    return out


# ---------------------------------------------------------------------- gate

def capsule_samples(x: float, z: float) -> list[tuple[float, float]]:
    """Centre, then 8 points on the capsule's circle (ground and clearance probes)."""
    return [(x, z)] + [(x + PLAYER_RADIUS * math.cos(a), z + PLAYER_RADIUS * math.sin(a))
                       for a in (k * math.pi / 4 for k in range(8))]


def validate_scene(scene: dict, bounds: dict[str, list[list[float]]],
                   heights: dict[str, list[float | None]] | None = None) -> dict:
    """Structural play gate. Returns {"ok", "checks": [{name, ok, detail}], "spawn"}.

    `heights`: for mesh colliders measured exactly (vertical rays at
    capsule_samples of the spawn), the surface height per sample. Those
    colliders are judged on their real surface instead of their bounding box,
    which on a real terrain spans the whole relief.
    """
    exact = heights or {}
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    entities = scene["entities"]
    spawns = [e for e in entities if "spawn" in (e.get("components") or {})]
    check("spawn_unique", len(spawns) == 1, f"{len(spawns)} point(s) d'apparition")

    missing = [e["entity_id"] for e in entities
               if (scene["assets"].get(e["asset_ref"]) or {}).get("media_type")
               == "model/gltf-binary"
               and ((e.get("components") or {}).get("collision") or {}).get("shape")
               not in SUPPORTED_SHAPES]
    check("collision_declared", not missing,
          "toutes les entités maillées ont une politique de collision" if not missing
          else f"sans collision : {', '.join(sorted(missing)[:8])}")

    bad = []
    for e in entities:
        interaction = (e.get("components") or {}).get("interaction")
        if not interaction:
            continue
        kind = interaction.get("kind")
        collision = (e.get("components") or {}).get("collision") or {}
        state = e.get("initial_state") or {}
        if kind not in SUPPORTED_INTERACTIONS:
            bad.append(f"{e['entity_id']}: type {kind!r} inconnu")
        elif kind == "door" and (collision.get("shape") != "box"
                                 or collision.get("body") != "kinematic"
                                 or not isinstance(state.get("open"), bool)
                                 or not -180 <= float(interaction.get("open_deg", 0)) <= 180):
            bad.append(f"{e['entity_id']}: porte sans collider cinématique ou état")
        elif kind == "pickup" and (not interaction.get("item") or collision.get("shape") != "none"):
            bad.append(f"{e['entity_id']}: objet sans item ou solide")
        elif kind == "toggle_audio" and "audio" not in (e.get("components") or {}):
            bad.append(f"{e['entity_id']}: activation sonore sans source")
    interactions = sum(1 for e in entities if (e.get("components") or {}).get("interaction"))
    # A real place (M6) is explored, not staged: interactions are optional there.
    required = not (len(spawns) == 1 and ((spawns[0].get("components") or {}).get("play") or {})
                    .get("require_interactions") is False)
    check("interactions_valid", not bad and (interactions > 0 or not required),
          ("; ".join(bad[:5]) if bad else f"{interactions} interaction(s)"
           + ("" if required else " (mode exploration : aucune requise)")))

    spawn_info = None
    if len(spawns) == 1:
        spawn = spawns[0]
        matrices = world_matrices({e["entity_id"]: e for e in entities})
        m = matrices[spawn["entity_id"]]
        sx, sy, sz = m[0][3], m[1][3], m[2][3]
        play_bounds = ((spawn["components"].get("play") or {}).get("bounds_m")) or BOUNDS
        inside = all(play_bounds["min"][i] <= v <= play_bounds["max"][i]
                     for i, v in enumerate((sx, sy, sz)))
        check("spawn_in_bounds", inside, f"spawn ({sx:.2f}, {sy:.2f}, {sz:.2f})")
        solids = [s for s in solid_aabbs(scene, bounds) if s[0] not in exact]
        below = [(eid, hi[1]) for eid, lo, hi in solids
                 if lo[0] <= sx <= hi[0] and lo[2] <= sz <= hi[2] and hi[1] <= sy + STEP_M]
        below += [(eid, samples[0]) for eid, samples in exact.items()
                  if samples and samples[0] is not None and samples[0] <= sy + STEP_M]
        ground = max(below, key=lambda item: item[1], default=None)
        grounded = ground is not None and sy - ground[1] <= 1.0
        check("spawn_grounded", grounded,
              f"sol : {ground[0]} à y={ground[1]:.2f}" if ground else "aucun sol sous le spawn")
        top = (ground[1] if ground else sy)
        lo_c = [sx - PLAYER_RADIUS, top + STEP_M, sz - PLAYER_RADIUS]
        hi_c = [sx + PLAYER_RADIUS, top + PLAYER_HEIGHT, sz + PLAYER_RADIUS]
        blocking = {eid for eid, lo, hi in solids
                    if all(lo[i] < hi_c[i] and hi[i] > lo_c[i] for i in range(3))}
        # Exact surfaces block only if they rise above a step within the capsule.
        blocking |= {eid for eid, samples in exact.items()
                     if any(h is not None and top + STEP_M < h for h in samples)}
        blocking = sorted(blocking)
        check("spawn_clear", not blocking,
              "capsule libre" if not blocking else f"capsule en collision : {', '.join(blocking)}")
        spawn_info = {"entity_id": spawn["entity_id"], "position_m": [sx, sy, sz],
                      "ground": ground[0] if ground else None,
                      "solid_colliders": len(solids) + len(exact),
                      "exact_surfaces": sorted(exact)}
    return {"ok": all(c["ok"] for c in checks), "checks": checks, "spawn": spawn_info,
            "capsule": {"radius_m": PLAYER_RADIUS, "height_m": PLAYER_HEIGHT}}
