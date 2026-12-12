"""Impact analysis for local edits: typed propagation + spatial query + derived hashes.

- Typed: each changed field kind propagates along annotated edges (port of
  the kit's `tools/studio_core.impact`, docs/world-factory/examples/
  dependencies.example.json). A material change never reaches collision/nav.
- Spatial: a geometry change also invalidates what its old/new bounds can
  affect (children, cast shadows on neighbours), from real world-space AABBs.
- Derived hashes: canonical hashes of the scene's mesh placement, collision
  boxes, navigation footprints, materials and audio, before/after the patch.
  They prove which derived data stays identical (AT-07) — collision/nav are
  descriptors derived from the canonical scene until Rapier/navmesh exist
  (M4), not baked artefacts.

Rotation is ignored by the AABB maths: every generator places entities with
rotation 0 (asserted, so a rotated entity fails loudly instead of lying).
"""

import math
from collections import defaultdict, deque

from app.domain.worldfactory import protocol

EDGES = [
    {"source": "entity", "target": "local_material", "when": ["material"], "emits": ["material"]},
    {"source": "local_material", "target": "preview", "when": ["material"], "emits": ["render"]},
    {"source": "entity", "target": "mesh", "when": ["geometry"], "emits": ["geometry"]},
    {"source": "mesh", "target": "collision", "when": ["geometry"], "emits": ["collision"]},
    {"source": "mesh", "target": "preview", "when": ["geometry"], "emits": ["render"]},
    {"source": "entity", "target": "footprint", "when": ["bounds"], "emits": ["bounds"]},
    {"source": "footprint", "target": "nav", "when": ["bounds"], "emits": ["nav"]},
    {"source": "mesh", "target": "shadows", "when": ["geometry"], "emits": ["render"]},
    {"source": "entity", "target": "audio_source", "when": ["audio"], "emits": ["audio"]},
    {"source": "audio_source", "target": "audio_mix", "when": ["audio"], "emits": ["audio"]},
]
DOMAINS = ("mesh", "collision", "nav", "materials", "audio")
NAV_MIN_HEIGHT_M = 0.3  # lower things (kerbs, ground) are walkable, not obstacles


def propagate(changes: dict[str, list[str]]) -> dict[str, list[str]]:
    outgoing = defaultdict(list)
    for edge in EDGES:
        outgoing[edge["source"]].append(edge)
    seen: dict[str, set[str]] = defaultdict(set)
    queue = deque((node, f) for node, fields in changes.items() for f in fields)
    while queue:
        node, field = queue.popleft()
        if field in seen[node]:
            continue
        seen[node].add(field)
        for edge in outgoing[node]:
            if field in edge["when"]:
                queue.extend((edge["target"], new) for new in edge["emits"])
    return {k: sorted(v) for k, v in sorted(seen.items())}


# ------------------------------------------------------------------ geometry

def _by_id(scene: dict) -> dict[str, dict]:
    return {e["entity_id"]: e for e in scene["entities"]}


def world_transform(entities: dict[str, dict], entity_id: str) -> tuple[list[float], list[float]]:
    """(position, scale) in world space following the parent chain."""
    entity = entities[entity_id]
    transform = entity["transform"]
    if any(abs(r) > 1e-9 for r in transform["rotation_deg"]):
        raise ValueError(f"{entity_id}: rotated entities are not supported by impact AABBs")
    position, scale = list(transform["position_m"]), list(transform["scale"])
    if entity["parent_id"] is None:
        return position, scale
    p_pos, p_scale = world_transform(entities, entity["parent_id"])
    return ([p_pos[i] + position[i] * p_scale[i] for i in range(3)],
            [p_scale[i] * scale[i] for i in range(3)])


def world_aabb(entities: dict[str, dict], entity_id: str,
               bounds: dict[str, list[list[float]]]) -> list[list[float]] | None:
    local = bounds.get(entities[entity_id]["asset_ref"])
    if local is None:
        return None
    pos, scale = world_transform(entities, entity_id)
    corners = [[pos[i] + local[k][i] * scale[i] for i in range(3)] for k in (0, 1)]
    return [[round(min(a, b), 4) for a, b in zip(*corners)],
            [round(max(a, b), 4) for a, b in zip(*corners)]]


def _overlap(a: list[list[float]], b: list[list[float]], margin: float) -> bool:
    return all(a[0][i] - margin <= b[1][i] and b[0][i] - margin <= a[1][i] for i in (0, 2))


def derived_hashes(scene: dict, bounds: dict[str, list[list[float]]]) -> dict[str, str]:
    entities = _by_id(scene)
    assets = scene["assets"]
    mesh, collision, nav, materials, audio = {}, {}, [], {}, {}
    for eid in sorted(entities):
        entity = entities[eid]
        sha = assets.get(entity["asset_ref"], {}).get("sha256")
        mesh[eid] = {"mesh": sha, "parent": entity["parent_id"],
                     "transform": entity["transform"]}
        box = world_aabb(entities, eid, bounds)
        if box is not None:
            collision[eid] = box
            if box[1][1] - box[0][1] >= NAV_MIN_HEIGHT_M:
                nav.append([box[0][0], box[0][2], box[1][0], box[1][2]])
        materials[eid] = {"mesh": sha, "override": (entity.get("overrides") or {}).get("material")}
        sound = (entity.get("components") or {}).get("audio")
        if sound:
            audio[eid] = {**sound, "sha256": assets.get(sound.get("asset_ref"), {}).get("sha256")}
    return {
        "mesh": protocol.canonical_hash(mesh),
        "collision": protocol.canonical_hash(collision),
        "nav": protocol.canonical_hash(sorted(nav)),
        "materials": protocol.canonical_hash(materials),
        "audio": protocol.canonical_hash(audio),
    }


def entity_hash(scene: dict, entity_id: str) -> str:
    return protocol.canonical_hash(_by_id(scene).get(entity_id))


def descendants(entities: dict[str, dict], entity_id: str) -> list[str]:
    found, frontier = [], [entity_id]
    while frontier:
        current = frontier.pop()
        for eid, entity in entities.items():
            if entity["parent_id"] == current:
                found.append(eid)
                frontier.append(eid)
    return sorted(found)


def analyse(before: dict, after: dict, entity_id: str, fields: list[str],
            bounds: dict[str, list[list[float]]]) -> dict:
    """Impact report of one entity edit, checked against the real result."""
    sun = (before.get("environment") or {}).get("sun") or {}
    elevation = math.radians(max(5.0, float(sun.get("elevation_deg", 38.0))))
    graph = propagate({"entity": fields})
    old_entities, new_entities = _by_id(before), _by_id(after)

    spatial: dict[str, list[str]] = {"children": [], "shadow_neighbours": []}
    if "geometry" in fields or "bounds" in fields:
        spatial["children"] = descendants(new_entities, entity_id)
        boxes = [b for b in (world_aabb(old_entities, entity_id, bounds),
                             world_aabb(new_entities, entity_id, bounds)) if b]
        height = max((b[1][1] for b in boxes), default=0.0)
        reach = height / math.tan(elevation)  # longest shadow the volume can cast
        moved = {entity_id, *spatial["children"]}
        for eid in sorted(new_entities):
            if eid in moved:
                continue
            box = world_aabb(new_entities, eid, bounds)
            if box and box[1][1] - box[0][1] >= NAV_MIN_HEIGHT_M and any(
                    _overlap(b, box, reach) for b in boxes):
                spatial["shadow_neighbours"].append(eid)

    h_before, h_after = derived_hashes(before, bounds), derived_hashes(after, bounds)
    unchanged = [d for d in DOMAINS if h_before[d] == h_after[d]]
    touched = {entity_id, *spatial["children"]}
    others_before = {e: entity_hash(before, e) for e in old_entities if e not in touched}
    others_after = {e: entity_hash(after, e) for e in new_entities if e not in touched}
    return {
        "entities": sorted(touched),
        "fields": sorted(fields),
        "graph": graph,
        "rebuild": sorted(n for n in graph if n != "entity"),
        "spatial": spatial,
        "derived_hashes": {"before": h_before, "after": h_after},
        "unchanged": unchanged,
        "changed": [d for d in DOMAINS if d not in unchanged],
        "other_entities_unchanged": others_before == others_after,
        "chunks": sorted({new_entities[e]["chunk_id"] for e in touched if e in new_entities}),
    }
