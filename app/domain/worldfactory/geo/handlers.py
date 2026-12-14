"""Task handlers of the address -> world pipeline (D031), run by the server CPU worker.

DAG (geo.plan): four cached acquisitions in parallel (relief, buildings,
roads, aerial photograph), then terrain draped with the photograph, roads,
buildings (volumes), building detail (roofs, materials, openings: D032),
world provenance, spawn, and the play gate. Each build stage is a
revision of its own, so the place appears step by step in the studio.
"""

import hashlib
import time

import shapely

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.worldfactory import catalogue
from app.domain.worldfactory.errors import WFError, unprocessable
from app.domain.worldfactory.generators import gameplay
from app.domain.worldfactory.generators.glb import parse_glb
from app.domain.worldfactory.geo import acquire, build, detail, fetch, imagery, stylize, trees
from app.domain.worldfactory.geo.sources import SOURCES
from app.domain.worldfactory.jobs import dependency_results
from app.domain.worldfactory.models import Asset, AssetVersion, World
from app.domain.worldfactory.runs import TaskContext, TaskOutcome

GEN = f"{build.GENERATOR_ID}@{build.GENERATOR_VERSION}"
DETAIL_GEN = f"{build.GENERATOR_ID}.detail@{detail.DETAIL_VERSION}"
LIBRARY_CATEGORY = "material/library"  # jobs.OUTPUTS["materials"]
# Layers whose absence degrades the world instead of failing it.
FALLBACKS = {"relief": "flat_terrain", "ortho": "plain_ground", "canopy": "no_trees"}


def plan() -> list[dict]:
    fetch_timeout = 240
    return [
        {"key": "fetch_relief", "handler": "geo.fetch", "title": "Relief (IGN RGE ALTI)",
         "weight": 2, "inputs": {"layer": "relief"}, "timeout_seconds": fetch_timeout},
        {"key": "fetch_buildings", "handler": "geo.fetch", "title": "Bâtiments (IGN BD TOPO)",
         "weight": 2, "inputs": {"layer": "buildings"}, "timeout_seconds": fetch_timeout},
        {"key": "fetch_roads", "handler": "geo.fetch", "title": "Voies (IGN BD TOPO)",
         "weight": 1, "inputs": {"layer": "roads"}, "timeout_seconds": fetch_timeout},
        {"key": "fetch_ortho", "handler": "geo.fetch", "title": "Photo aérienne (IGN BD ORTHO)",
         "weight": 1, "inputs": {"layer": "ortho"}, "timeout_seconds": fetch_timeout},
        {"key": "fetch_canopy", "handler": "geo.fetch", "title": "Hauteurs LiDAR (IGN LiDAR HD)",
         "weight": 1, "inputs": {"layer": "canopy"}, "timeout_seconds": fetch_timeout},
        {"key": "terrain", "handler": "geo.terrain", "title": "Relief réel et sol",
         "weight": 2, "depends_on": ["fetch_relief", "fetch_buildings", "fetch_ortho",
                                     "fetch_roads", "fetch_canopy"]},
        {"key": "roads", "handler": "geo.roads", "title": "Voies drapées sur le relief",
         "weight": 2, "depends_on": ["terrain", "fetch_roads"]},
        {"key": "buildings", "handler": "geo.buildings", "title": "Bâtiments extrudés",
         "weight": 3, "depends_on": ["terrain", "fetch_buildings", "roads"]},
        {"key": "detail", "handler": "geo.detail", "title": "Toits, matériaux et ouvertures",
         "weight": 3, "depends_on": ["terrain", "fetch_buildings", "buildings", "fetch_ortho"]},
        {"key": "vegetation", "handler": "geo.vegetation", "title": "Arbres (LiDAR HD)",
         "weight": 2, "depends_on": ["terrain", "fetch_canopy", "fetch_buildings", "buildings"]},
        {"key": "provenance", "handler": "geo.provenance", "title": "Provenance et attribution",
         "weight": 1, "depends_on": ["terrain", "roads", "buildings", "detail", "vegetation",
                                     "fetch_relief", "fetch_buildings", "fetch_roads",
                                     "fetch_ortho", "fetch_canopy"]},
        {"key": "playable", "handler": "geo.playable", "title": "Point d'apparition et limites",
         "weight": 1, "depends_on": ["provenance", "terrain", "fetch_buildings", "fetch_roads"]},
        {"key": "validate", "handler": "play.validate", "title": "Validation jouable et promotion stable",
         "weight": 1, "depends_on": ["playable"]},
    ]


STYLES = ("stylized", "photo")


async def _style(db: AsyncSession, ctx: TaskContext) -> str:
    """Look chosen at creation; worlds created before the choice existed are "photo"."""
    world = (await db.execute(select(World).where(
        World.id == ctx.world_id, World.tenant_id == ctx.tenant_id))).scalar_one()
    style = (world.brief or {}).get("style")
    return style if style in STYLES else "photo"


async def _world_aoi(db: AsyncSession, ctx: TaskContext) -> dict:
    world = (await db.execute(select(World).where(
        World.id == ctx.world_id, World.tenant_id == ctx.tenant_id))).scalar_one()
    if not world.aoi:
        raise unprocessable("not_a_real_place", "ce monde n'a pas de zone géographique")
    return world.aoi


def _source_ref(record, source_id: str | None = None) -> build.SourceRef:
    sid = source_id or record.source_id
    return build.SourceRef(
        source_id=sid,
        source_version=(f"{record.dataset} ({record.source_updated})" if record.source_updated
                        else record.dataset),
        acquired_at=record.acquired_at.isoformat() if record.acquired_at else None,
        license_ref=SOURCES[sid].license_ref)


async def _acquisition(db: AsyncSession, ctx: TaskContext, result: dict):
    acquisition_id = (result.get("acquisition") or {}).get("acquisition_id")
    if not acquisition_id:
        return None, None
    return await acquire.load(db, ctx.tenant_id, acquisition_id)


async def _terrain(db: AsyncSession, ctx: TaskContext, area: dict,
                   terrain_result: dict) -> tuple[build.Terrain, build.SourceRef | None]:
    relief = None
    source = None
    if terrain_result.get("relief_acquisition_id"):
        record, relief = await acquire.load(db, ctx.tenant_id,
                                            terrain_result["relief_acquisition_id"])
        source = _source_ref(record)
    terrain = build.make_terrain(area, relief, terrain_result.get("fallback_h0"))
    return terrain, (None if terrain.flat else source)


async def _publish(db: AsyncSession, ctx: TaskContext, asset_ref: str, builder, category: str,
                   tags: list[str], params: dict,
                   generator_version: str = build.GENERATOR_VERSION) -> tuple[dict, bool]:
    resolved = await catalogue.ensure_generated(
        db, ctx.tenant_id, asset_ref=asset_ref, build=builder, validate=parse_glb,
        media_type="model/gltf-binary", category=category, tags=tags,
        cache_inputs={"generator": build.GENERATOR_ID,
                      "generator_version": generator_version,
                      "asset_ref": asset_ref, "params": params})
    return catalogue.descriptor(resolved.version), resolved.reused


def _entity(entity_id: str, asset_ref: str, position, components: dict,
            rotation=(0.0, 0.0, 0.0)) -> dict:
    return {"entity_id": entity_id, "parent_id": None, "asset_ref": asset_ref,
            "transform": {"position_m": [round(v, 4) for v in position],
                          "rotation_deg": list(rotation), "scale": [1.0, 1.0, 1.0]},
            "overrides": {}, "components": components, "initial_state": {},
            "chunk_id": build.CHUNK}


def _environment(seed, library_ref: str | None = None) -> dict:
    environment = {"sun": {"azimuth_deg": 210.0, "elevation_deg": 40.0}, "sky": "clear",
                   "time_of_day": "afternoon", "seed": seed}
    if library_ref:
        environment["materials"] = {"library": library_ref}
    return environment


async def _material_library(db: AsyncSession, tenant_id: str) -> tuple[str, dict] | None:
    """Reuse first: the tenant's newest M5 PBR library, if one was ever produced."""
    row = (await db.execute(
        select(Asset, AssetVersion)
        .join(AssetVersion, AssetVersion.asset_pk == Asset.id)
        .where(Asset.tenant_id == tenant_id, Asset.category == LIBRARY_CATEGORY,
               AssetVersion.status == "validated")
        .order_by(AssetVersion.created_at.desc(), AssetVersion.id.desc())
        .limit(1))).first()
    if row is None:
        return None
    asset, version = row
    return f"{asset.asset_id}@{version.version}", catalogue.descriptor(version)


async def _stylized_ground(db: AsyncSession, ctx: TaskContext, area: dict, deps: dict,
                           ortho_record, ortho) -> tuple[bytes, dict, list[float]]:
    """Ground map in the stylised palette: BD TOPO roadways, lawns seen on the photo."""
    bbox = list(ortho_record.request["bbox"]) if ortho_record else \
        [round(v, 2) for v in area["bbox_projected"]]
    photo = None
    if ortho_record is not None:
        try:
            photo = imagery.decode(ortho, bbox)
        except ValueError:
            photo = None
    roads_record, roads = await _acquisition(db, ctx, deps.get("fetch_roads") or {})
    surfaces = []
    if roads_record is not None:
        plans, _ = build.plan_roads(area, roads or {}, _source_ref(roads_record))
        e0, n0 = area["origin"]["e"], area["origin"]["n"]
        for road in plans:
            projected = shapely.transform(
                road.surface, lambda pts: pts * [1.0, -1.0] + [e0, n0])
            surfaces.append((projected, road.path))
    canopy = None
    canopy_record, raw = await _acquisition(db, ctx, deps.get("fetch_canopy") or {})
    if canopy_record is not None:
        try:
            canopy = trees.parse_bil(raw, canopy_record.request["width"],
                                     canopy_record.request["height"])
        except ValueError:
            canopy = None
    png, stats = stylize.ground_texture(tuple(bbox), surfaces, photo, canopy)
    return png, stats, bbox


# ------------------------------------------------------------------- handlers

async def geo_fetch(factory: async_sessionmaker[AsyncSession], ctx: TaskContext) -> TaskOutcome:
    started = time.perf_counter()
    layer = ctx.inputs.get("layer")
    async with factory() as db:
        area = await _world_aoi(db, ctx)
        if layer == "relief":
            descriptor = acquire.relief_descriptor(area)
        elif layer == "ortho":
            descriptor = acquire.ortho_descriptor(area)
        elif layer == "canopy":
            descriptor = acquire.canopy_descriptor(area)
        elif layer in acquire.LAYERS:
            descriptor = acquire.wfs_descriptor(area, layer)
        else:
            raise unprocessable("invalid_layer", f"couche inconnue : {layer}")
        try:
            acquired = await acquire.acquire(db, ctx.tenant_id, ctx.world_id, descriptor)
        except acquire.AcquisitionError as exc:
            if layer in ("ortho", "canopy"):  # unusable: plain ground / no trees, said so
                return TaskOutcome(result={
                    "layer": layer, "fallback": FALLBACKS[layer], "fallback_reason": str(exc),
                    "source_id": descriptor["source_id"], "external_cost": "0"})
            raise WFError(422, "geo_data_unusable", str(exc)) from exc
        except fetch.GeoUnavailable as exc:
            final = not exc.retryable or ctx.attempt >= 2
            if layer in FALLBACKS and final:
                # Documented fallback (flat terrain, plain ground), never silent.
                return TaskOutcome(result={
                    "layer": layer, "fallback": FALLBACKS[layer],
                    "fallback_reason": exc.reason, "source_id": exc.source_id,
                    "external_cost": "0"})
            if exc.retryable and not final:
                raise RuntimeError(f"source indisponible ({exc.source_id}) : {exc.reason}") from exc
            raise WFError(503, "geo_unavailable",
                          f"{SOURCES[exc.source_id].name if exc.source_id in SOURCES else exc.source_id}"
                          f" indisponible : {exc.reason}") from exc
    return TaskOutcome(result={
        "layer": layer, "acquisition": acquire.acquisition_wire(acquired.record),
        "reused": acquired.reused, "external_cost": "0",
        "duration_ms": round((time.perf_counter() - started) * 1000, 1)})


async def geo_terrain(factory: async_sessionmaker[AsyncSession], ctx: TaskContext) -> TaskOutcome:
    started = time.perf_counter()
    async with factory() as db:
        deps = await dependency_results(db, ctx)
        area = await _world_aoi(db, ctx)
        relief_record, relief = await _acquisition(db, ctx, deps["fetch_relief"])
        _, buildings = await _acquisition(db, ctx, deps["fetch_buildings"])
        ortho_record, ortho = await _acquisition(db, ctx, deps.get("fetch_ortho") or {})
        style = await _style(db, ctx)
        grounds = sorted(float(f["properties"]["altitude_minimale_sol"])
                         for f in (buildings or {}).get("features", [])
                         if isinstance((f.get("properties") or {}).get("altitude_minimale_sol"),
                                       (int, float)))
        fallback_h0 = grounds[len(grounds) // 2] if grounds else None
        terrain = build.make_terrain(area, relief, fallback_h0)
        source = _source_ref(relief_record) if relief_record and not terrain.flat else None
        params = {"grid": terrain.grid, "h0": terrain.h0, "flat": terrain.flat,
                  "heights_hash": build.short_hash([round(h, 3) for h in terrain.heights])}
        ortho_bbox = ortho_record.request["bbox"] if ortho_record else None
        texture, mime, material_name, ground_stats = ortho, "image/jpeg", "geo-ground-ortho", None
        if style == "stylized":
            texture, ground_stats, ortho_bbox = await _stylized_ground(
                db, ctx, area, deps, ortho_record, ortho)
            mime, material_name = "image/png", "geo-ground-stylized"
            params["stylized"] = {"png": hashlib.sha256(texture).hexdigest()[:16],
                                  "bbox": ortho_bbox}
        elif ortho_record:
            params["ortho"] = {"sha256": ortho_record.sha256, "bbox": ortho_bbox}
        asset_ref = f"geo-terrain-{build.short_hash(params)}@{build.GENERATOR_VERSION}"
        descriptor, reused = await _publish(db, ctx, asset_ref,
                                            lambda: build.terrain_glb(terrain, texture, ortho_bbox,
                                                                      mime, material_name),
                                            "terrain/real", ["terrain", "real-place", "rge-alti"],
                                            params)
        await db.commit()
    if terrain.flat:
        relief_prov = build.prov("elevation", "estimated",
                                 "relief indisponible : terrain plat à l'altitude médiane du sol "
                                 "des bâtiments (BD TOPO)" if fallback_h0 is not None
                                 else "relief indisponible : terrain plat")
    else:
        relief_prov = build.prov(
            "elevation", "observed" if not terrain.filled else "derived",
            f"grille RGE ALTI au pas de {terrain.grid['spacing_m']:.2f} m, interpolation plane"
            + (f" ; {terrain.filled} point(s) sans donnée complétés par voisinage"
               if terrain.filled else ""), source)
    if style == "stylized":
        ground_prov = build.prov(
            "ground_appearance", "derived",
            "sol stylisé : chaussées et chemins tracés d'après la BD TOPO, pelouses détectées "
            "sur la photographie aérienne (indice de vert)" if ortho_record else
            "sol stylisé : chaussées et chemins tracés d'après la BD TOPO (photo aérienne "
            "indisponible : pas de pelouses détectées)",
            _source_ref(ortho_record) if ortho_record else None)
    elif ortho_record:
        request = ortho_record.request
        pixel_m = (request["bbox"][2] - request["bbox"][0]) / request["width"]
        ground_prov = build.prov(
            "ground_appearance", "observed",
            f"photographie aérienne BD ORTHO drapée sur le relief ({request['width']} px, "
            f"{pixel_m:.2f} m par pixel) ; date de prise de vue non renvoyée par le service",
            _source_ref(ortho_record))
    else:
        reason = (deps.get("fetch_ortho") or {}).get("fallback_reason")
        ground_prov = build.prov("ground_appearance", "unknown",
                                 "photographie aérienne indisponible : sol uni"
                                 + (f" ({reason})" if reason else ""))
    lows, highs = min(terrain.heights), max(terrain.heights)
    entity = _entity("terrain", asset_ref, (0.0, 0.0, 0.0), {
        "label": "Relief réel", "collision": {"shape": "mesh"},
        "terrain": {"h0_m": terrain.h0, "relief_m": round(highs - lows, 2),
                    "spacing_m": terrain.grid["spacing_m"], "flat": terrain.flat,
                    "datum": "NGF-IGN69 (altitude orthométrique)",
                    "imagery": ("sol stylisé" if style == "stylized" else
                                "BD ORTHO 20 cm" if ortho_record else None),
                    "style": style},
        "provenance": [relief_prov, ground_prov],
    })
    half = area["size_m"] / 2
    return TaskOutcome(
        operations=[
            {"op": "asset.bind", "asset_ref": asset_ref, "asset": descriptor},
            {"op": "environment.set", "environment": _environment(ctx.seed)},
            {"op": "entity.upsert", "entity": entity},
        ],
        reason=("Relief réel : " + (f"{highs - lows:.1f} m de dénivelé sur {area['size_m']:g} m"
                                    if not terrain.flat else "terrain plat (relief indisponible)")
                + (", sol stylisé" if style == "stylized" else
                   ", photo aérienne IGN drapée" if ortho_record else ", sans photo aérienne")),
        impact={"entities": ["terrain"], "chunks": [build.CHUNK],
                "aabb": {"min": [-half, lows - terrain.h0, -half],
                         "max": [half, highs - terrain.h0, half]}},
        result={"generator": GEN, "h0": terrain.h0, "flat": terrain.flat,
                "filled": terrain.filled, "fallback_h0": fallback_h0,
                "relief_acquisition_id": relief_record.id if relief_record else None,
                "ortho": bool(ortho_record) and style == "photo", "style": style,
                "ground": ground_stats,
                "classification": relief_prov["classification"], "reused": reused,
                "external_cost": "0",
                "duration_ms": round((time.perf_counter() - started) * 1000, 1)})


async def geo_roads(factory: async_sessionmaker[AsyncSession], ctx: TaskContext) -> TaskOutcome:
    started = time.perf_counter()
    async with factory() as db:
        deps = await dependency_results(db, ctx)
        area = await _world_aoi(db, ctx)
        terrain, _ = await _terrain(db, ctx, area, deps["terrain"])
        record, roads = await _acquisition(db, ctx, deps["fetch_roads"])
        plans, stats = build.plan_roads(area, roads or {}, _source_ref(record))
        triangles = build.terrain_triangles(terrain)
        tree = build.STRtree(triangles)
        over_imagery = bool(deps["terrain"].get("ortho"))
        stylized = deps["terrain"].get("style") == "stylized"
        operations, ids, reuse = [], [], {"reused": 0, "created": 0}
        for road in plans:
            glb = road.glb(terrain, tree, triangles, over_imagery, stylized)
            if glb is None:
                continue
            params = {"feature_id": road.feature_id, "glb": build.short_hash(list(glb))}
            asset_ref = f"{road.entity_id}-{params['glb']}@{build.GENERATOR_VERSION}"
            descriptor, reused = await _publish(db, ctx, asset_ref, lambda glb=glb: glb,
                                                "infrastructure/real-road",
                                                ["road", "real-place", "bdtopo"], params)
            reuse["reused" if reused else "created"] += 1
            operations.append({"op": "asset.bind", "asset_ref": asset_ref, "asset": descriptor})
            operations.append({"op": "entity.upsert", "entity": _entity(
                road.entity_id, asset_ref, (0.0, 0.0, 0.0), road.components)})
            ids.append(road.entity_id)
        await db.commit()
    result = {"generator": GEN, "stats": stats, "entities": len(ids), "catalogue": reuse,
              "external_cost": "0", "duration_ms": round((time.perf_counter() - started) * 1000, 1)}
    if not operations:
        result["empty"] = True
        return TaskOutcome(result=result)
    return TaskOutcome(operations=operations,
                       reason=f"{len(ids)} voie(s) réelle(s) drapée(s) sur le relief",
                       impact={"entities": ids, "chunks": [build.CHUNK], "aabb": None},
                       result=result)


async def geo_buildings(factory: async_sessionmaker[AsyncSession], ctx: TaskContext) -> TaskOutcome:
    started = time.perf_counter()
    async with factory() as db:
        deps = await dependency_results(db, ctx)
        area = await _world_aoi(db, ctx)
        terrain, relief_source = await _terrain(db, ctx, area, deps["terrain"])
        record, buildings = await _acquisition(db, ctx, deps["fetch_buildings"])
        plans, stats = build.plan_buildings(area, buildings or {}, terrain, _source_ref(record),
                                            relief_source)
        operations, ids, reuse = [], [], {"reused": 0, "created": 0}
        for plan_ in plans:
            asset_ref = (f"{plan_.entity_id}-{build.short_hash(plan_.params)}"
                         f"@{build.GENERATOR_VERSION}")
            descriptor, reused = await _publish(db, ctx, asset_ref, plan_.glb,
                                                "architecture/real-building",
                                                ["building", "real-place", "bdtopo"], plan_.params)
            reuse["reused" if reused else "created"] += 1
            operations.append({"op": "asset.bind", "asset_ref": asset_ref, "asset": descriptor})
            operations.append({"op": "entity.upsert", "entity": _entity(
                plan_.entity_id, asset_ref, plan_.position, plan_.components)})
            ids.append(plan_.entity_id)
        await db.commit()
    result = {"generator": GEN, "stats": stats, "entities": len(ids), "catalogue": reuse,
              "external_cost": "0", "duration_ms": round((time.perf_counter() - started) * 1000, 1)}
    if not operations:
        result["empty"] = True
        return TaskOutcome(result=result)
    observed = stats["height"].get("observed", 0)
    return TaskOutcome(operations=operations,
                       reason=(f"{len(ids)} bâtiment(s) réel(s) extrudé(s), "
                               f"{observed} hauteur(s) mesurée(s)"),
                       impact={"entities": ids, "chunks": [build.CHUNK], "aabb": None},
                       result=result)


async def geo_detail(factory: async_sessionmaker[AsyncSession], ctx: TaskContext) -> TaskOutcome:
    """D032: roofs from measured roof heights, land-registry materials, openings per floor."""
    started = time.perf_counter()
    async with factory() as db:
        deps = await dependency_results(db, ctx)
        area = await _world_aoi(db, ctx)
        terrain, relief_source = await _terrain(db, ctx, area, deps["terrain"])
        record, buildings = await _acquisition(db, ctx, deps["fetch_buildings"])
        bdtopo = _source_ref(record)
        plans, _ = build.plan_buildings(area, buildings or {}, terrain, bdtopo, relief_source)
        photo, photo_source, photo_note = None, None, None
        ortho_record, ortho = await _acquisition(db, ctx, deps.get("fetch_ortho") or {})
        style = await _style(db, ctx)
        if ortho_record is not None:
            try:
                photo = imagery.decode(ortho, ortho_record.request["bbox"])
                photo_source = _source_ref(ortho_record)
            except ValueError as exc:
                photo_note = str(exc)
        details, stats = detail.plan_details(area, plans, terrain, bdtopo, photo, photo_source,
                                              style)
        operations, ids, reuse = [], [], {"reused": 0, "created": 0}
        for item in details:
            asset_ref = (f"{item.entity_id}-d{build.short_hash(item.params)}"
                         f"@{detail.DETAIL_VERSION}")
            descriptor, reused = await _publish(db, ctx, asset_ref, item.glb,
                                                "architecture/real-building-detail",
                                                ["building", "real-place", "bdtopo", "detail"],
                                                item.params, generator_version=detail.DETAIL_VERSION)
            reuse["reused" if reused else "created"] += 1
            position = next(p.position for p in plans if p.entity_id == item.entity_id)
            operations.append({"op": "asset.bind", "asset_ref": asset_ref, "asset": descriptor})
            operations.append({"op": "entity.upsert", "entity": _entity(
                item.entity_id, asset_ref, position, item.components)})
            ids.append(item.entity_id)
        library = await _material_library(db, ctx.tenant_id)
        await db.commit()
    if library:
        operations.insert(0, {"op": "asset.bind", "asset_ref": library[0], "asset": library[1]})
        operations.insert(1, {"op": "environment.set",
                              "environment": _environment(ctx.seed, library[0])})
    result = {"generator": DETAIL_GEN, "stats": stats, "entities": len(ids), "catalogue": reuse,
              "material_library": library[0] if library else None,
              "roof_photo_unavailable": photo_note, "external_cost": "0",
              "duration_ms": round((time.perf_counter() - started) * 1000, 1)}
    if not ids:
        result["empty"] = True
        return TaskOutcome(result=result)
    pitched = sum(1 for d in details if d.roof.rise_m > 0)
    known = stats["wall_material"].get("observed", 0)
    return TaskOutcome(
        operations=operations,
        reason=(f"{len(ids)} bâtiment(s) habillé(s) : {pitched} toit(s) à pans mesuré(s), "
                f"{known} matériau(x) de mur connu(s)"
                + (f", {stats['simplified']} volume(s) simplifié(s) (tour, monument…)"
                   if stats.get("simplified") else "")
                + (f", {stats['roof_photo']} toit(s) en photo aérienne"
                   if stats.get("roof_photo") else "")
                + (", façades et toits stylisés (kit Blender)" if style == "stylized" else "")
                + (", bibliothèque PBR réutilisée" if library else "")),
        impact={"entities": ids, "chunks": [build.CHUNK], "aabb": None},
        result=result)


async def geo_vegetation(factory: async_sessionmaker[AsyncSession],
                         ctx: TaskContext) -> TaskOutcome:
    """Trees measured by the LiDAR HD canopy heights, drawn as stylised trees."""
    started = time.perf_counter()
    async with factory() as db:
        deps = await dependency_results(db, ctx)
        area = await _world_aoi(db, ctx)
        canopy_record, raw = await _acquisition(db, ctx, deps["fetch_canopy"])
        if canopy_record is None:
            reason = deps["fetch_canopy"].get("fallback_reason")
            return TaskOutcome(result={"empty": True, "trees": 0, "unavailable": reason,
                                       "external_cost": "0"})
        terrain, relief_source = await _terrain(db, ctx, area, deps["terrain"])
        b_record, buildings = await _acquisition(db, ctx, deps["fetch_buildings"])
        plans, _ = build.plan_buildings(area, buildings or {}, terrain, _source_ref(b_record),
                                        relief_source)
        e0, n0 = area["origin"]["e"], area["origin"]["n"]
        footprints = []
        for plan_ in plans:
            cx, _, cz = plan_.position
            for polygon in plan_.footprint:
                footprints.append(shapely.transform(
                    polygon, lambda pts, cx=cx, cz=cz: (pts + [cx, cz]) * [1.0, -1.0] + [e0, n0]))
        request = canopy_record.request
        try:
            heights = trees.parse_bil(raw, request["width"], request["height"])
        except ValueError as exc:
            return TaskOutcome(result={"empty": True, "trees": 0, "unavailable": str(exc),
                                       "external_cost": "0"})
        found, stats = trees.detect(heights, tuple(request["bbox"]), footprints)
        if not found:
            await db.commit()
            return TaskOutcome(result={"empty": True, "trees": 0, "stats": stats,
                                       "external_cost": "0"})
        glb = trees.trees_glb(found, terrain.height_local, e0, n0)
        params = {"canopy": canopy_record.sha256,
                  "trees": build.short_hash([[t.e, t.n, t.height_m, t.crown_radius_m]
                                             for t in found]),
                  "terrain": deps["terrain"].get("h0")}
        asset_ref = f"geo-trees-{build.short_hash(params)}@{trees.TREES_VERSION}"
        descriptor, reused = await _publish(db, ctx, asset_ref, lambda: glb,
                                            "vegetation/real-trees",
                                            ["tree", "real-place", "lidar-hd"], params,
                                            generator_version=trees.TREES_VERSION)
        await db.commit()
    source = _source_ref(canopy_record)
    heights_m = sorted(t.height_m for t in found)
    entity = _entity("vegetation", asset_ref, (0.0, 0.0, 0.0), {
        "label": f"Arbres ({len(found)}, LiDAR HD)",
        "collision": {"shape": "none"},
        "vegetation": {"trees": len(found),
                       "median_height_m": heights_m[len(heights_m) // 2],
                       "max_height_m": heights_m[-1],
                       "canopy_m2": stats["canopy_m2"]},
        "provenance": [
            build.prov("position", "observed",
                       f"{len(found)} cime(s) : sommets locaux du modèle de hauteur LiDAR HD "
                       f"(50 cm), hors emprises de bâtiments", source),
            build.prov("height_m", "observed",
                       "hauteur de chaque cime au-dessus du sol (LiDAR HD)", source),
            build.prov("crown_radius_m", "derived",
                       "rayon du disque de même surface que la couronne (pixels de végétation "
                       "rattachés à la cime la plus proche)", source),
            build.prov("shape", "estimated",
                       "forme stylisée (tronc, couronne arrondie) ; essence non connue"),
        ],
    })
    return TaskOutcome(
        operations=[{"op": "asset.bind", "asset_ref": asset_ref, "asset": descriptor},
                    {"op": "entity.upsert", "entity": entity}],
        reason=f"{len(found)} arbre(s) mesuré(s) par le LiDAR HD",
        impact={"entities": ["vegetation"], "chunks": [build.CHUNK], "aabb": None},
        result={"trees": len(found), "stats": stats, "reused": reused, "external_cost": "0",
                "duration_ms": round((time.perf_counter() - started) * 1000, 1)})


async def geo_provenance(factory: async_sessionmaker[AsyncSession],
                         ctx: TaskContext) -> TaskOutcome:
    """World-level provenance: AOI, frame, sources with licence and attribution, counts."""
    async with factory() as db:
        deps = await dependency_results(db, ctx)
        world = (await db.execute(select(World).where(
            World.id == ctx.world_id, World.tenant_id == ctx.tenant_id))).scalar_one()
        area = dict(world.aoi)
    terrain = deps["terrain"]
    area["origin"] = {**area["origin"], "h": terrain.get("h0")}
    sources, unavailable = [], []
    latest: dict[str, str | None] = {}  # one attribution line per dataset, latest update
    for key in ("fetch_relief", "fetch_buildings", "fetch_roads", "fetch_ortho", "fetch_canopy"):
        if key not in deps:  # plans created before the aerial photograph
            continue
        result = deps[key]
        acquisition = result.get("acquisition")
        if not acquisition:
            unavailable.append({"layer": result.get("layer"), "source_id": result.get("source_id"),
                                "fallback": result.get("fallback"),
                                "reason": result.get("fallback_reason")})
            continue
        source = SOURCES[acquisition["source_id"]]
        updated = acquisition.get("source_updated")
        if source.source_id == "ign-rgealti":
            updated = updated or "2024, production arrêtée"
        sources.append({**source.wire(), "layer": result.get("layer"),
                        "acquisition_id": acquisition["acquisition_id"],
                        "sha256": acquisition["sha256"],
                        "acquired_at": acquisition["acquired_at"],
                        "source_updated": updated, "feature_count": acquisition["feature_count"]})
        previous = latest.get(source.source_id)
        latest[source.source_id] = max(filter(None, (previous, updated)), default=None)
    attribution = [SOURCES[sid].attribution(updated) for sid, updated in latest.items()]
    counts: dict[str, int] = {}
    for key in ("buildings", "roads", "detail"):
        stats = deps[key].get("stats") or {}
        for bucket in ("height", "width", "roof", "wall_material", "roof_material", "floors"):
            for classification, n in (stats.get(bucket) or {}).items():
                counts[f"{key}.{bucket}.{classification}"] = n
        if stats.get("simplified"):
            counts[f"{key}.simplified"] = stats["simplified"]
        if stats.get("roof_photo"):
            counts[f"{key}.roof_photo"] = stats["roof_photo"]
    provenance = {
        "mode": "real_address",
        "generator": GEN,
        "photorealistic": False,
        "render_style": terrain.get("style", "photo"),
        "ground_imagery": ("stylized" if terrain.get("style") == "stylized" else
                           "observed" if terrain.get("ortho") else "unavailable"),
        "geographic_fidelity": "measured",
        "aoi": area,
        "sources": sources,
        "unavailable": unavailable,
        "attribution": attribution,
        "classification_counts": counts,
        "categories": ["observed", "derived", "estimated", "fictional", "unknown"],
        "limits": [
            "Matériaux de murs et de toits : codes des fichiers fonciers, connus pour les "
            "logements seulement ; sinon teinte neutre, jamais devinée. Avec la photo "
            "aérienne, les toits montrent la photo elle-même.",
            "Toits en photo : la photo n'est pas prise à la verticale ; le décalage des "
            "toits est mesuré une fois sur la photo (inclinaison commune à la zone) et "
            "corrigé. Une mosaïque de plusieurs clichés peut laisser des toits décalés.",
            "Hauteur de toiture mesurée, forme du toit supposée (croupe) ; lucarnes, "
            "cheminées et terrasses non modélisées.",
            "Fenêtres et vitrines disposées régulièrement : leur nombre d'étages est "
            "mesuré, leur position est fictive.",
            "Tours, monuments, églises, arènes : la source ne décrit que l'emprise et la "
            "hauteur ; volumes simplifiés, sans façade inventée (ex. : tour Eiffel en "
            "blocs empilés, sans piliers ni treillis).",
            "Sol : photographie aérienne réelle (BD ORTHO) ; ombres, voitures et "
            "passants du jour de la prise de vue compris. Les bâtiments hauts y "
            "apparaissent légèrement inclinés : leur toit peut déborder sur le sol voisin.",
            "Trottoirs, mobilier et végétation non modélisés en 3D (visibles seulement "
            "sur la photo du sol).",
            "Ponts posés sur le relief ; tunnels exclus.",
            "Intérieurs fictifs ou absents.",
        ],
    }
    return TaskOutcome(
        operations=[{"op": "provenance.set", "provenance": provenance}],
        reason="Provenance et attribution des sources publiées",
        impact={"entities": [], "chunks": [], "aabb": None},
        result={"sources": len(sources), "unavailable": unavailable, "attribution": attribution,
                "external_cost": "0"})


async def geo_playable(factory: async_sessionmaker[AsyncSession], ctx: TaskContext) -> TaskOutcome:
    async with factory() as db:
        deps = await dependency_results(db, ctx)
        area = await _world_aoi(db, ctx)
        terrain, relief_source = await _terrain(db, ctx, area, deps["terrain"])
        b_record, buildings = await _acquisition(db, ctx, deps["fetch_buildings"])
        r_record, roads = await _acquisition(db, ctx, deps["fetch_roads"])
        b_plans, _ = build.plan_buildings(area, buildings or {}, terrain, _source_ref(b_record),
                                          relief_source)
        r_plans, _ = build.plan_roads(area, roads or {}, _source_ref(r_record)) if r_record \
            else ([], {})
        spawn = build.choose_spawn(area, terrain, b_plans, r_plans)
        asset_ref = gameplay.ref("spawn-marker")
        build_fn, category, tags = gameplay.ASSETS[asset_ref]
        resolved = await catalogue.ensure_generated(
            db, ctx.tenant_id, asset_ref=asset_ref, build=build_fn, validate=parse_glb,
            media_type="model/gltf-binary", category=category, tags=list(tags),
            cache_inputs={"generator": gameplay.GENERATOR_ID,
                          "generator_version": gameplay.GENERATOR_VERSION,
                          "asset_ref": asset_ref, "params": {}})
        await db.commit()
    entity = _entity("spawn-point", asset_ref, spawn["position"], {
        "label": "Point d'apparition",
        "collision": {"shape": "none"},
        "spawn": {"yaw_deg": spawn["yaw_deg"]},
        "play": {"hidden": True, "bounds_m": build.play_bounds(area, terrain),
                 "mode": "explore", "require_interactions": False},
        "provenance": [build.prov("position", "derived", f"spawn : {spawn['reason']}, hors des "
                                  "emprises de bâtiments, posé sur le relief")],
    }, rotation=(0.0, spawn["yaw_deg"], 0.0))
    return TaskOutcome(
        operations=[{"op": "asset.bind", "asset_ref": asset_ref,
                     "asset": catalogue.descriptor(resolved.version)},
                    {"op": "entity.upsert", "entity": entity}],
        reason=f"Point d'apparition ({spawn['reason']}) et limites de la zone jouable",
        playable=True,
        impact={"entities": ["spawn-point"], "chunks": [build.CHUNK], "aabb": None},
        result={"spawn": spawn, "external_cost": "0"})


HANDLERS = {
    "geo.fetch": geo_fetch,
    "geo.terrain": geo_terrain,
    "geo.roads": geo_roads,
    "geo.buildings": geo_buildings,
    "geo.detail": geo_detail,
    "geo.vegetation": geo_vegetation,
    "geo.provenance": geo_provenance,
    "geo.playable": geo_playable,
}
