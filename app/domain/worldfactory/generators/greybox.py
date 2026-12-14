"""Deterministic greybox generator for the M1 live-build fixture.

Not photorealistic, not geographic: a fictional 100×100 m block with terrain,
a road with sidewalks, five building volumes, their gable roofs and one
appearance variant. Output depends only on the seed. Each stage returns the
GLB assets it needs plus the typed operations of one revision.
"""

import random
from collections.abc import Callable
from dataclasses import dataclass, field

from app.domain.worldfactory.generators.glb import Material, MeshBuilder

GENERATOR_ID = "terralyo.greybox"
GENERATOR_VERSION = "1.0.0"
WORLD_SIZE_M = 100.0
ROAD_WIDTH_M = 8.0
SIDEWALK_WIDTH_M = 2.5
CHUNK = "central"
FLOOR_M = 3.0
GROUND_FLOOR_EXTRA_M = 0.6
# Sun per time of day (interpreted brief, M7); the runtime lights from the sun.
SUN_BY_TIME = {"morning": (110.0, 22.0), "afternoon": (220.0, 38.0), "sunset": (285.0, 7.0)}
PALETTE = {
    "ochre": Material((0.78, 0.53, 0.26, 1.0), roughness=0.85, name="render-ochre"),
    "cream": Material((0.86, 0.80, 0.66, 1.0), roughness=0.9, name="render-cream"),
    "rose": Material((0.80, 0.55, 0.50, 1.0), roughness=0.9, name="render-rose"),
    "grey": Material((0.58, 0.58, 0.56, 1.0), roughness=0.9, name="render-grey"),
    "brick": Material((0.55, 0.24, 0.16, 1.0), roughness=0.9, name="brick-red"),
}

GRASS = Material((0.36, 0.42, 0.30, 1.0), roughness=0.95, name="ground-grass")
ASPHALT = Material((0.16, 0.16, 0.17, 1.0), roughness=0.85, name="road-asphalt")
CONCRETE = Material((0.62, 0.61, 0.58, 1.0), roughness=0.9, name="sidewalk-concrete")
NEUTRAL = Material((0.70, 0.70, 0.68, 1.0), roughness=0.9, name="greybox-neutral")
ROOF = Material((0.45, 0.27, 0.22, 1.0), roughness=0.8, name="roof-terracotta")
OCHRE = Material((0.78, 0.53, 0.26, 1.0), roughness=0.85, name="render-ochre")


@dataclass(frozen=True)
class AssetSpec:
    """A catalogue asset this stage needs. `build` runs only on a cache miss."""

    asset_ref: str
    build: Callable[[], bytes]
    category: str
    params: dict = field(default_factory=dict)
    tags: tuple[str, ...] = ()
    media_type: str = "model/gltf-binary"

    @property
    def data(self) -> bytes:
        return self.build()

    @property
    def cache_inputs(self) -> dict:
        """Everything that determines the bytes (generator cache key)."""
        return {"generator": GENERATOR_ID, "generator_version": GENERATOR_VERSION,
                "asset_ref": self.asset_ref, "params": self.params}


@dataclass(frozen=True)
class Stage:
    assets: list[AssetSpec]
    # Operations without asset.bind (added by the handler once blobs exist).
    operations: list[dict]
    reason: str
    entity_ids: list[str]
    aabb: dict | None


@dataclass(frozen=True)
class Building:
    entity_id: str
    x: float
    z: float
    width: float
    depth: float
    height: float
    roof_height: float


def _ref(name: str) -> str:
    return f"{name}@{GENERATOR_VERSION}"


def entity(entity_id: str, asset_ref: str, position: tuple[float, float, float],
           scale: tuple[float, float, float] = (1.0, 1.0, 1.0), *, parent_id: str | None = None,
           components: dict | None = None) -> dict:
    return {
        "entity_id": entity_id,
        "parent_id": parent_id,
        "asset_ref": asset_ref,
        "transform": {
            "position_m": [round(v, 4) for v in position],
            "rotation_deg": [0.0, 0.0, 0.0],
            "scale": [round(v, 4) for v in scale],
        },
        "overrides": {},
        "components": components or {},
        "initial_state": {},
        "chunk_id": CHUNK,
    }


def layout(seed: int, params: dict | None = None) -> list[Building]:
    """Buildings on both sides of a north–south road, deterministic.

    Without params: the M1 fixture (five buildings), unchanged. With params
    (an interpreted brief, M7): `building_count` 3–8, `floors` {min, max}
    (3 m per floor plus a ground-floor allowance)."""
    rng = random.Random(seed)
    edge = ROAD_WIDTH_M / 2 + SIDEWALK_WIDTH_M + 1.0
    if not params:
        slots = [(-1, -24.0), (-1, 0.0), (-1, 24.0), (1, -14.0), (1, 14.0)]
        heights = None
    else:
        count = max(3, min(8, int(params.get("building_count", 5))))
        left = (count + 1) // 2
        right = count - left

        def row(n: int) -> list[float]:
            # Evenly spaced along z in [-36, 36]; at most 4 per side (no overlap).
            return [0.0] if n == 1 else [round(-31.5 + i * 63.0 / (n - 1), 2) for i in range(n)]

        slots = [(-1, z) for z in row(left)] + [(1, z) for z in row(right)]
        floors = params.get("floors") or {}
        lo = max(1, min(6, int(floors.get("min", 2))))
        hi = max(lo, min(6, int(floors.get("max", 4))))
        heights = (lo, hi)
    buildings = []
    for i, (side, z) in enumerate(slots, start=1):
        width = round(rng.uniform(8.0, 12.0), 2)
        depth = round(rng.uniform(10.0, 15.0), 2)
        if heights is None:
            height = round(rng.uniform(6.0, 13.0), 2)
        else:
            height = round(rng.randint(*heights) * FLOOR_M + GROUND_FLOOR_EXTRA_M, 2)
        x = side * (edge + width / 2)
        buildings.append(Building(
            entity_id=f"building-{i:03d}", x=round(x, 3), z=round(z + rng.uniform(-2, 2), 3),
            width=width, depth=depth, height=height,
            roof_height=round(min(4.0, width * 0.35), 2),
        ))
    return buildings


def _unit_box(material: Material) -> bytes:
    builder = MeshBuilder()
    builder.add_box((0.0, 0.5, 0.0), (1.0, 1.0, 1.0), material, "volume")
    return builder.to_glb()


def _material_params(material: Material) -> dict:
    return {"material": material.name, "base_color": list(material.base_color),
            "roughness": material.roughness}


def _ground_glb() -> bytes:
    ground = MeshBuilder()
    ground.add_box((0.0, -0.25, 0.0), (WORLD_SIZE_M, 0.5, WORLD_SIZE_M), GRASS, "ground")
    return ground.to_glb()


def _road_glb() -> bytes:
    road = MeshBuilder()
    road.add_box((0.0, 0.01, 0.0), (ROAD_WIDTH_M, 0.02, WORLD_SIZE_M), ASPHALT, "carriageway")
    offset = ROAD_WIDTH_M / 2 + SIDEWALK_WIDTH_M / 2
    for side in (-1, 1):
        road.add_box((side * offset, 0.075, 0.0), (SIDEWALK_WIDTH_M, 0.15, WORLD_SIZE_M),
                     CONCRETE, "sidewalk")
    return road.to_glb()


def _roof_glb() -> bytes:
    roof = MeshBuilder()
    roof.add_gable_roof((0.0, 0.0, 0.0), 1.0, 1.0, 1.0, ROOF, "gable")
    return roof.to_glb()


def stage_terrain(seed: int, params: dict | None = None) -> Stage:
    half = WORLD_SIZE_M / 2
    time_of_day = (params or {}).get("time_of_day", "afternoon")
    azimuth, elevation = SUN_BY_TIME.get(time_of_day, SUN_BY_TIME["afternoon"])
    operations = [
        {"op": "environment.set", "environment": {
            "sun": {"azimuth_deg": azimuth, "elevation_deg": elevation},
            "sky": "clear", "time_of_day": time_of_day if time_of_day in SUN_BY_TIME
            else "afternoon", "seed": seed,
        }},
        {"op": "entity.upsert", "entity": entity(
            "terrain", _ref("terrain-flat"), (0.0, 0.0, 0.0),
            components={"collision": {"shape": "mesh"}, "label": "Terrain"})},
        {"op": "entity.upsert", "entity": entity(
            "road-main", _ref("road-straight"), (0.0, 0.0, 0.0),
            components={"label": "Rue principale", "road": {"width_m": ROAD_WIDTH_M}})},
    ]
    return Stage(
        assets=[
            AssetSpec(_ref("terrain-flat"), _ground_glb, "terrain/ground",
                      {"size_m": WORLD_SIZE_M, **_material_params(GRASS)}, ("terrain", "flat")),
            AssetSpec(_ref("road-straight"), _road_glb, "infrastructure/road",
                      {"length_m": WORLD_SIZE_M, "width_m": ROAD_WIDTH_M,
                       "sidewalk_m": SIDEWALK_WIDTH_M}, ("road", "sidewalk")),
        ],
        operations=operations,
        reason="Terrain plat 100×100 m et rue avec trottoirs générés",
        entity_ids=["terrain", "road-main"],
        aabb={"min": [-half, -0.5, -half], "max": [half, 0.2, half]},
    )


def stage_volumes(seed: int, params: dict | None = None) -> Stage:
    buildings = layout(seed, params)
    operations = [
        {"op": "entity.upsert", "entity": entity(
            b.entity_id, _ref("building-volume"), (b.x, 0.0, b.z), (b.width, b.height, b.depth),
            components={"label": f"Bâtiment {b.entity_id[-3:]}",
                        "dimensions_m": [b.width, b.height, b.depth]})}
        for b in buildings
    ]
    return Stage(
        assets=[AssetSpec(_ref("building-volume"), lambda: _unit_box(NEUTRAL),
                          "architecture/volume", {"unit": "box", **_material_params(NEUTRAL)},
                          ("building", "greybox"))],
        operations=operations,
        reason=("Cinq volumes de bâtiments instanciés depuis un seul maillage partagé"
                if not params else f"{len(buildings)} volumes de bâtiments ({_floors_text(params)}) "
                "instanciés depuis un seul maillage partagé"),
        entity_ids=[b.entity_id for b in buildings],
        aabb=_aabb(buildings),
    )


def _floors_text(params: dict) -> str:
    floors = params.get("floors") or {}
    lo, hi = floors.get("min", 2), floors.get("max", 4)
    return f"{lo} étage(s)" if lo == hi else f"{lo} à {hi} étages"


def _has_gable(params: dict | None, index: int) -> bool:
    roof = (params or {}).get("roof", "gable")
    return roof == "gable" or (roof == "mixed" and index % 2 == 0)


def stage_roofs(seed: int, params: dict | None = None) -> Stage:
    buildings = layout(seed, params)
    operations = []
    for index, b in enumerate(buildings):
        if not _has_gable(params, index):
            continue  # flat roof: the volume's top is the roof
        # Child of the building: local units are relative to the unit volume
        # scaled by the parent (width, height, depth).
        operations.append({"op": "entity.upsert", "entity": entity(
            f"roof-{b.entity_id[-3:]}", _ref("roof-gable"), (0.0, 1.0, 0.0),
            (1.04, b.roof_height / b.height, 1.04), parent_id=b.entity_id,
            components={"label": f"Toiture {b.entity_id[-3:]}",
                        "roof": {"type": "gable", "height_m": b.roof_height}})})
    if not params:
        reason = "Toitures à deux pans ajoutées comme composants enfants des cinq bâtiments"
    else:
        reason = (f"{len(operations)} toiture(s) à deux pans, "
                  f"{len(buildings) - len(operations)} toit(s) plat(s)")
    gables = [op["entity"] for op in operations]
    return Stage(
        assets=[AssetSpec(_ref("roof-gable"), _roof_glb, "architecture/roof",
                          {"type": "gable", **_material_params(ROOF)}, ("roof", "terracotta"))]
        if gables else [],
        operations=operations,
        reason=reason,
        entity_ids=[e["entity_id"] for e in gables],
        aabb=_aabb(buildings, extra_height=4.0),
    )


def stage_facade_variant(seed: int, params: dict | None = None) -> Stage:
    buildings = layout(seed, params)
    palette = [c for c in (params or {}).get("palette", []) if c in PALETTE]
    if not palette:
        target = buildings[2]
        return Stage(
            assets=[AssetSpec(_ref("building-volume-ochre"), lambda: _unit_box(OCHRE),
                              "architecture/volume", {"unit": "box", **_material_params(OCHRE)},
                              ("building", "ochre", "render"))],
            operations=[{"op": "entity.upsert", "entity": entity(
                target.entity_id, _ref("building-volume-ochre"), (target.x, 0.0, target.z),
                (target.width, target.height, target.depth),
                components={"label": f"Bâtiment {target.entity_id[-3:]}",
                            "dimensions_m": [target.width, target.height, target.depth]})}],
            reason=f"Enduit ocre appliqué au {target.entity_id} ; les quatre autres inchangés",
            entity_ids=[target.entity_id],
            aabb=_aabb([target], extra_height=4.0),
        )
    # Interpreted brief: each building takes a colour of the palette (seeded order).
    rng = random.Random(seed ^ 0x5EED)
    order = [palette[i % len(palette)] for i in range(len(buildings))]
    rng.shuffle(order)
    assets, operations = {}, []
    for b, colour in zip(buildings, order):
        material = PALETTE[colour]
        ref = _ref(f"building-volume-{colour}")
        assets[ref] = AssetSpec(ref, lambda m=material: _unit_box(m), "architecture/volume",
                                {"unit": "box", **_material_params(material)},
                                ("building", colour, "render"))
        operations.append({"op": "entity.upsert", "entity": entity(
            b.entity_id, ref, (b.x, 0.0, b.z), (b.width, b.height, b.depth),
            components={"label": f"Bâtiment {b.entity_id[-3:]}",
                        "dimensions_m": [b.width, b.height, b.depth], "palette": colour})})
    return Stage(
        assets=list(assets.values()), operations=operations,
        reason=f"Façades colorées selon le brief : {', '.join(palette)}",
        entity_ids=[b.entity_id for b in buildings], aabb=_aabb(buildings, extra_height=4.0))


def _aabb(buildings: list[Building], extra_height: float = 0.0) -> dict:
    return {
        "min": [min(b.x - b.width / 2 for b in buildings), 0.0,
                min(b.z - b.depth / 2 for b in buildings)],
        "max": [max(b.x + b.width / 2 for b in buildings),
                max(b.height for b in buildings) + extra_height,
                max(b.z + b.depth / 2 for b in buildings)],
    }


STAGES = {
    "greybox.terrain": stage_terrain,
    "greybox.volumes": stage_volumes,
    "greybox.roofs": stage_roofs,
    "greybox.facade_variant": stage_facade_variant,
}

PLAN = [
    ("greybox.terrain", "Terrain et rue", 2),
    ("greybox.volumes", "Volumes des bâtiments", 3),
    ("greybox.roofs", "Toitures", 2),
    ("greybox.facade_variant", "Variante d'enduit", 1),
]
