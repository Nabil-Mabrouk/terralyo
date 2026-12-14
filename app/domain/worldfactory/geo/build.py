"""Raw geographic data -> local-frame geometry and field provenance (D031).

Pure functions (no I/O): offline-testable on fixtures. Every number that
reaches the scene says where it comes from (classification per field,
docs/world-factory/docs/04-geospatial.md):
- observed: read from the source (BD TOPO footprint and height, road width);
- derived: computed from observed data (base altitude from the DEM, height
  from roof and ground altitudes, draped road surface);
- estimated: documented default (height from floor count, road width by class,
  flat roof, flat terrain without DEM);
- fictional: invented for display (facade colours).
"""

import hashlib
import json
import math
from dataclasses import dataclass, field

import shapely
from shapely.geometry import MultiPolygon, Point, Polygon, box, shape
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, unary_union
from shapely.strtree import STRtree

from app.domain.worldfactory.generators.glb import Material, MeshPart, encode_glb
from app.domain.worldfactory.geo import stylize
from app.domain.worldfactory.geo.acquire import NODATA

GENERATOR_ID = "terralyo.geo"
GENERATOR_VERSION = "1.0.0"
CHUNK = "aoi"

STOREY_M = 3.0  # estimate per floor when only the floor count is known
DEFAULT_HEIGHT_M = 6.0
MIN_FOOTPRINT_M2 = 2.0
SIMPLIFY_M = 0.05
WALL_SINK_M = 0.6  # walls go below the lowest ground point: no gap on slopes
ROAD_LIFT_M = 0.06
EXCLUDED_STATES = {"En projet"}
DETAIL_ATTRIBUTES = ("hauteur", "altitude_minimale_sol", "altitude_minimale_toit",
                     "altitude_maximale_toit", "nombre_d_etages", "materiaux_des_murs",
                     "materiaux_de_la_toiture", "usage_1", "usage_2", "construction_legere",
                     "nature")

# Default carriageway widths by BD TOPO road nature, when not measured (estimated).
ROAD_WIDTH_BY_NATURE = {
    "Type autoroutier": 10.0, "Route à 2 chaussées": 7.0, "Route à 1 chaussée": 5.0,
    "Rond-point": 7.0, "Bretelle": 5.0, "Route empierrée": 3.0, "Chemin": 3.0,
    "Piste cyclable": 2.0, "Escalier": 2.0, "Sentier": 1.5, "Bac ou liaison maritime": 0.0,
}
DEFAULT_ROAD_WIDTH_M = 4.0

GRASS = Material((0.40, 0.45, 0.32, 1.0), roughness=0.95, name="geo-ground")
FACADE = Material((0.78, 0.74, 0.66, 1.0), roughness=0.9, name="geo-facade-neutral")
LIGHT = Material((0.62, 0.64, 0.66, 1.0), roughness=0.8, name="geo-light-structure")
ROOF = Material((0.36, 0.34, 0.33, 1.0), roughness=0.85, name="geo-roof-flat")
ASPHALT = Material((0.20, 0.20, 0.21, 1.0), roughness=0.85, name="geo-road")
PATH = Material((0.55, 0.50, 0.42, 1.0), roughness=0.95, name="geo-path")
# Over an aerial photograph the real roadway is visible in the image: the road
# entities stay (selection, navigation) as a light translucent veil.
ASPHALT_OVER_IMAGERY = Material((0.20, 0.20, 0.21, 0.22), roughness=0.85,
                                name="geo-road-veil", alpha_mode="BLEND")
PATH_OVER_IMAGERY = Material((0.55, 0.50, 0.42, 0.22), roughness=0.95,
                             name="geo-path-veil", alpha_mode="BLEND")


def ortho_material(image: bytes, mime: str = "image/jpeg",
                   name: str = "geo-ground-ortho") -> Material:
    """Ground draped with an image covering the area (aerial photograph or stylised map)."""
    return Material((1.0, 1.0, 1.0, 1.0), roughness=1.0, name=name, texture=image,
                    texture_mime=mime)


def stylized_road_material(path: bool) -> Material:
    """Opaque, in the exact colour the stylised ground paints under it (seamless)."""
    r, g, b = stylize.srgb_to_linear(stylize.PATH if path else stylize.ROAD)
    return Material((r, g, b, 1.0), roughness=0.9,
                    name="geo-path-stylized" if path else "geo-road-stylized")


class BuildError(ValueError):
    """The data cannot produce a world (no usable terrain, empty AOI...)."""


# ------------------------------------------------------------------ provenance

@dataclass(frozen=True)
class SourceRef:
    source_id: str
    source_version: str | None
    acquired_at: str | None
    license_ref: str | None


def prov(field_name: str, classification: str, method: str, source: SourceRef | None = None,
         feature_id: str | None = None, confidence: float | None = None) -> dict:
    """One provenance record (protocol/schemas/provenance.schema.json)."""
    return {"field": field_name, "classification": classification,
            "source_id": source.source_id if source else None,
            "source_version": source.source_version if source else None,
            "source_feature_id": feature_id,
            "acquired_at": source.acquired_at if source else None,
            "license_ref": source.license_ref if source else None,
            "method": method, "confidence": confidence}


# --------------------------------------------------------------------- terrain

@dataclass
class Terrain:
    grid: dict
    heights: list[float]  # absolute altitude (NGF-IGN69), row-major from the south-west
    filled: int  # samples without data, filled from neighbours (estimated)
    flat: bool  # no DEM at all: flat at h0 (estimated)
    origin_e: float
    origin_n: float
    h0: float

    def _abs_at(self, e: float, n: float) -> float:
        g = self.grid
        s = g["spacing_m"]
        u = min(max((e - g["min_e"]) / s, 0.0), g["cols"] - 1.000001)
        v = min(max((n - g["min_n"]) / s, 0.0), g["rows"] - 1.000001)
        c, r = int(u), int(v)
        fu, fv = u - c, v - r
        cols = g["cols"]
        h00 = self.heights[r * cols + c]
        h01 = self.heights[r * cols + c + 1]
        h10 = self.heights[(r + 1) * cols + c]
        h11 = self.heights[(r + 1) * cols + c + 1]
        # Same split as the mesh: triangle (00, 01, 11) below the diagonal, (00, 11, 10) above.
        if fv <= fu:
            return h00 + fu * (h01 - h00) + fv * (h11 - h01)
        return h00 + fv * (h10 - h00) + fu * (h11 - h10)

    def height_local(self, x: float, z: float) -> float:
        """Ground height in the local frame (exactly on the terrain mesh)."""
        return self._abs_at(self.origin_e + x, self.origin_n - z) - self.h0

    def local_vertex(self, r: int, c: int) -> tuple[float, float, float]:
        g = self.grid
        e = g["min_e"] + c * g["spacing_m"]
        n = g["min_n"] + r * g["spacing_m"]
        return (e - self.origin_e, self.heights[r * g["cols"] + c] - self.h0, -(n - self.origin_n))


def fill_nodata(values: list[float], cols: int, rows: int) -> tuple[list[float], int]:
    """Fill NODATA samples from valid neighbours (repeated); returns (values, filled)."""
    out = [None if v <= NODATA + 1 else float(v) for v in values]
    missing = sum(1 for v in out if v is None)
    if missing == len(out):
        return [], missing
    for _ in range(cols + rows):
        if all(v is not None for v in out):
            break
        nxt = list(out)
        for i, v in enumerate(out):
            if v is not None:
                continue
            r, c = divmod(i, cols)
            around = [out[rr * cols + cc] for rr, cc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1))
                      if 0 <= rr < rows and 0 <= cc < cols and out[rr * cols + cc] is not None]
            if around:
                nxt[i] = sum(around) / len(around)
        out = nxt
    return [float(v) for v in out], missing  # type: ignore[arg-type]


def make_terrain(area: dict, relief: dict | None, fallback_h0: float | None = None) -> Terrain:
    origin = area["origin"]
    if relief:
        grid = relief["grid"]
        heights, filled = fill_nodata(relief["elevations"], grid["cols"], grid["rows"])
    else:
        grid, heights, filled = None, [], 0
    if not heights:
        # No DEM (source down or no coverage): flat at the best known altitude.
        min_e, min_n, max_e, max_n = area["bbox_projected"]
        grid = {"min_e": min_e, "min_n": min_n, "spacing_m": max_e - min_e, "cols": 2, "rows": 2}
        h = fallback_h0 if fallback_h0 is not None else 0.0
        return Terrain(grid, [h] * 4, 0, True, origin["e"], origin["n"], h)
    terrain = Terrain(grid, heights, filled, False, origin["e"], origin["n"], 0.0)
    terrain.h0 = round(terrain._abs_at(origin["e"], origin["n"]), 3)
    return terrain


def terrain_glb(terrain: Terrain, ortho: bytes | None = None,
                ortho_bbox: list[float] | None = None, mime: str = "image/jpeg",
                material_name: str = "geo-ground-ortho") -> bytes:
    """Terrain mesh; with `ortho`, the image covering `ortho_bbox` (projected
    min_e, min_n, max_e, max_n) is draped on it (north up, no reprojection)."""
    g = terrain.grid
    cols, rows, s = g["cols"], g["rows"], g["spacing_m"]
    positions: list[float] = []
    normals: list[float] = []
    uvs: list[float] | None = [] if ortho is not None else None
    if ortho is not None and not ortho_bbox:
        raise ValueError("an aerial image needs its bbox")
    for r in range(rows):
        for c in range(cols):
            positions.extend(round(v, 4) for v in terrain.local_vertex(r, c))
            if uvs is not None:
                e = g["min_e"] + c * s
                n = g["min_n"] + r * s
                min_e, min_n, max_e, max_n = ortho_bbox  # type: ignore[misc]
                uvs.extend((round((e - min_e) / (max_e - min_e), 6),
                            round((max_n - n) / (max_n - min_n), 6)))
            # Central differences; local z = -north, so dh/dz = -dh/dn.
            h = terrain.heights
            hl = h[r * cols + max(c - 1, 0)]
            hr = h[r * cols + min(c + 1, cols - 1)]
            hs = h[max(r - 1, 0) * cols + c]
            hn = h[min(r + 1, rows - 1) * cols + c]
            dx = (hr - hl) / (s * (min(c + 1, cols - 1) - max(c - 1, 0)) or 1.0)
            dn = (hn - hs) / (s * (min(r + 1, rows - 1) - max(r - 1, 0)) or 1.0)
            nx, ny, nz = -dx, 1.0, dn
            length = math.sqrt(nx * nx + ny * ny + nz * nz)
            normals.extend((round(nx / length, 5), round(ny / length, 5), round(nz / length, 5)))
    indices: list[int] = []
    for r in range(rows - 1):
        for c in range(cols - 1):
            i00, i01 = r * cols + c, r * cols + c + 1
            i10, i11 = (r + 1) * cols + c, (r + 1) * cols + c + 1
            indices.extend((i00, i01, i11, i00, i11, i10))  # +Y facing (local z = -north)
    material = ortho_material(ortho, mime, material_name) if ortho is not None else GRASS
    return encode_glb([MeshPart(positions, normals, indices, material, "terrain", uvs)])


def terrain_triangles(terrain: Terrain) -> list[Polygon]:
    """Terrain triangles in the (x, z) plane, same split as the mesh."""
    g = terrain.grid
    out = []
    for r in range(g["rows"] - 1):
        for c in range(g["cols"] - 1):
            p00, p01 = terrain.local_vertex(r, c), terrain.local_vertex(r, c + 1)
            p10, p11 = terrain.local_vertex(r + 1, c), terrain.local_vertex(r + 1, c + 1)
            out.append(Polygon([(p00[0], p00[2]), (p01[0], p01[2]), (p11[0], p11[2])]))
            out.append(Polygon([(p00[0], p00[2]), (p11[0], p11[2]), (p10[0], p10[2])]))
    return out


# -------------------------------------------------------------------- geometry

class _Mesh:
    def __init__(self) -> None:
        self.positions: list[float] = []
        self.normals: list[float] = []
        self.indices: list[int] = []

    def tri(self, p0, p1, p2, normal) -> None:
        """Triangle whose winding agrees with `normal` (glTF: CCW = front)."""
        ux, uy, uz = (p1[i] - p0[i] for i in range(3))
        vx, vy, vz = (p2[i] - p0[i] for i in range(3))
        cross = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
        if sum(cross[i] * normal[i] for i in range(3)) < 0:
            p1, p2 = p2, p1
        if abs(cross[0]) + abs(cross[1]) + abs(cross[2]) < 1e-12:
            return  # degenerate
        base = len(self.positions) // 3
        for p in (p0, p1, p2):
            self.positions.extend(round(v, 4) for v in p)
            self.normals.extend(normal)
        self.indices.extend((base, base + 1, base + 2))

    def part(self, material: Material, name: str) -> MeshPart | None:
        if not self.indices:
            return None
        return MeshPart(self.positions, self.normals, self.indices, material, name)


def _polygons(geom) -> list[Polygon]:
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return list(geom.geoms)
    if hasattr(geom, "geoms"):
        return [p for g in geom.geoms for p in _polygons(g)]
    return []


def _triangles(polygon: Polygon) -> list[list[tuple[float, float]]]:
    return [list(t.exterior.coords)[:3]
            for t in shapely.constrained_delaunay_triangles(polygon).geoms]


def to_local_2d(geom: dict, origin_e: float, origin_n: float):
    """GeoJSON (projected E, N[, H]) -> shapely geometry in the (x, z) plane."""
    geometry = shape(geom)
    # 2D only (Z dropped): x = E - E0, z = -(N - N0).
    return shapely.transform(geometry, lambda pts: (pts - [origin_e, origin_n]) * [1.0, -1.0])


def aoi_box(area: dict) -> Polygon:
    half = area["size_m"] / 2
    return box(-half, -half, half, half)


def short_hash(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"))
                          .encode()).hexdigest()[:10]


# ------------------------------------------------------------------- buildings

@dataclass
class BuildingPlan:
    entity_id: str
    feature_id: str
    position: tuple[float, float, float]
    footprint: list[Polygon]  # relative to position, (x, z) plane
    height_m: float
    light: bool
    clipped: bool
    components: dict
    params: dict = field(default_factory=dict)
    attributes: dict = field(default_factory=dict)  # BD TOPO fields used by geo.detail (D032)
    outline: list[Polygon] = field(default_factory=list)  # unclipped footprint, if clipped

    def glb(self) -> bytes:
        walls, roof = _Mesh(), _Mesh()
        top = self.height_m
        for polygon in self.footprint:
            polygon = orient(polygon, sign=1.0)  # exterior CCW, holes CW in (x, z)
            for ring in [polygon.exterior, *polygon.interiors]:
                coords = list(ring.coords)
                for (ax, az), (bx, bz) in zip(coords, coords[1:]):
                    dx, dz = bx - ax, bz - az
                    length = math.hypot(dx, dz)
                    if length < 1e-6:
                        continue
                    normal = (dz / length, 0.0, -dx / length)  # outward from the solid
                    a0, b0 = (ax, -WALL_SINK_M, az), (bx, -WALL_SINK_M, bz)
                    a1, b1 = (ax, top, az), (bx, top, bz)
                    walls.tri(a0, b0, b1, normal)
                    walls.tri(a0, b1, a1, normal)
            for tri in _triangles(polygon):
                roof.tri(*[(x, top, z) for x, z in tri], (0.0, 1.0, 0.0))
        parts = [p for p in (walls.part(LIGHT if self.light else FACADE, "walls"),
                             roof.part(ROOF, "roof")) if p]
        return encode_glb(parts)


def building_height(props: dict, source: SourceRef, fid: str) -> tuple[float, dict]:
    hauteur = props.get("hauteur")
    if isinstance(hauteur, (int, float)) and hauteur > 0:
        return float(hauteur), prov("height_m", "observed", "hauteur BD TOPO (sol à gouttière)",
                                    source, fid)
    roof, ground = props.get("altitude_maximale_toit"), props.get("altitude_minimale_sol")
    if isinstance(roof, (int, float)) and isinstance(ground, (int, float)) and roof > ground:
        return round(float(roof - ground), 2), prov(
            "height_m", "derived", "altitude maximale du toit − altitude minimale du sol (BD TOPO)",
            source, fid)
    floors = props.get("nombre_d_etages")
    if isinstance(floors, int) and floors > 0:
        return floors * STOREY_M, prov(
            "height_m", "estimated", f"{floors} étage(s) × {STOREY_M:g} m (hypothèse)", source, fid)
    return DEFAULT_HEIGHT_M, prov("height_m", "estimated",
                                  f"hauteur inconnue : {DEFAULT_HEIGHT_M:g} m par défaut", None, fid)


def plan_buildings(area: dict, collection: dict, terrain: Terrain, bdtopo: SourceRef,
                   relief: SourceRef | None) -> tuple[list[BuildingPlan], dict]:
    clip = aoi_box(area)
    origin = area["origin"]
    plans: list[BuildingPlan] = []
    stats = {"features": 0, "kept": 0, "clipped": 0, "excluded": [], "height": {}}
    for feature in collection.get("features") or []:
        stats["features"] += 1
        props = feature.get("properties") or {}
        fid = str(props.get("cleabs") or feature.get("id") or "")
        if not fid or not feature.get("geometry"):
            stats["excluded"].append({"id": fid or None, "reason": "sans identifiant ni géométrie"})
            continue
        if props.get("etat_de_l_objet") in EXCLUDED_STATES:
            stats["excluded"].append({"id": fid, "reason": props["etat_de_l_objet"]})
            continue
        geometry = to_local_2d(feature["geometry"], origin["e"], origin["n"])
        if not geometry.is_valid:
            geometry = shapely.make_valid(geometry)
        clipped_geom = geometry.intersection(clip)
        parts = [p.simplify(SIMPLIFY_M, preserve_topology=True)
                 for p in _polygons(clipped_geom)]
        parts = [p for p in parts if p.is_valid and p.area >= MIN_FOOTPRINT_M2]
        if not parts:
            stats["excluded"].append({"id": fid, "reason": "hors zone ou trop petit"})
            continue
        clipped = clipped_geom.area < geometry.area - 0.01
        stats["clipped"] += int(clipped)
        footprint = unary_union(parts)
        cx, cz = footprint.centroid.x, footprint.centroid.y
        ground = [terrain.height_local(x, z) for p in parts for x, z in p.exterior.coords]
        base = min(ground)
        height, height_prov = building_height(props, bdtopo, fid)
        stats["height"][height_prov["classification"]] = \
            stats["height"].get(height_prov["classification"], 0) + 1
        relative = [shapely.transform(p, lambda pts, cx=cx, cz=cz: pts - [cx, cz]) for p in parts]
        usage = props.get("usage_1") or "Indifférencié"
        light = bool(props.get("construction_legere"))
        provenance = [
            prov("footprint", "observed",
                 "emprise BD TOPO" + (", découpée à la zone" if clipped else "")
                 + f", simplifiée à {SIMPLIFY_M * 100:g} cm", bdtopo, fid),
            height_prov,
            prov("base_altitude_m",
                 "estimated" if terrain.flat else "derived",
                 "point le plus bas du relief sous l'emprise (RGE ALTI)" if not terrain.flat
                 else "relief indisponible : sol plat", relief if not terrain.flat else None, fid),
            prov("roof_shape", "estimated", "toit plat : forme de toiture non mesurée", None, fid),
            prov("facade", "fictional", "teinte neutre : façades non observées", None, fid),
        ]
        entity_id = f"bati-{fid[-12:].lower()}"
        params = {"feature_id": fid, "footprint": [list(map(list, p.exterior.coords)) for p in relative],
                  "holes": [[list(map(list, r.coords)) for r in p.interiors] for p in relative],
                  "height_m": height, "light": light}
        plans.append(BuildingPlan(
            entity_id=entity_id, feature_id=fid,
            position=(round(cx, 3), round(base, 3), round(cz, 3)),
            footprint=relative, height_m=round(height, 2), light=light, clipped=clipped,
            params=params,
            attributes={k: props.get(k) for k in DETAIL_ATTRIBUTES},
            outline=[shapely.transform(p, lambda pts, cx=cx, cz=cz: pts - [cx, cz])
                     for p in _polygons(geometry)] if clipped else [],
            components={
                "label": f"Bâtiment — {usage.lower()}",
                "collision": {"shape": "mesh"},
                "geo": {"source_feature_id": fid, "usage": usage, "usage_2": props.get("usage_2"),
                        "nature": props.get("nature"), "floors": props.get("nombre_d_etages"),
                        "wall_material_code": props.get("materiaux_des_murs"),
                        "roof_material_code": props.get("materiaux_de_la_toiture"),
                        "roof_max_altitude_m": props.get("altitude_maximale_toit"),
                        "roof_min_altitude_m": props.get("altitude_minimale_toit"),
                        "ground_min_altitude_m": props.get("altitude_minimale_sol"),
                        "rnb_id": props.get("identifiants_rnb"),
                        "planimetric_precision_m": props.get("precision_planimetrique"),
                        "altimetric_precision_m": props.get("precision_altimetrique"),
                        "light_structure": light, "clipped": clipped},
                "dimensions_footprint_m2": round(footprint.area, 1),
                "provenance": provenance,
            }))
    stats["kept"] = len(plans)
    plans.sort(key=lambda p: p.entity_id)
    return plans, stats


# ----------------------------------------------------------------------- roads

@dataclass
class RoadPlan:
    entity_id: str
    feature_id: str
    surface: Polygon | MultiPolygon
    width_m: float
    path: bool
    components: dict

    def glb(self, terrain: Terrain, tree: STRtree, triangles: list[Polygon],
            over_imagery: bool = False, stylized: bool = False) -> bytes | None:
        mesh = _Mesh()
        for index in tree.query(self.surface):
            tri = triangles[index]
            piece = tri.intersection(self.surface)
            for polygon in _polygons(piece):
                if polygon.area < 1e-4:
                    continue
                for t in _triangles(polygon):
                    pts = [(x, terrain.height_local(x, z) + ROAD_LIFT_M, z) for x, z in t]
                    ux, uy, uz = (pts[1][i] - pts[0][i] for i in range(3))
                    vx, vy, vz = (pts[2][i] - pts[0][i] for i in range(3))
                    n = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
                    length = math.sqrt(sum(v * v for v in n)) or 1.0
                    n = tuple(v / length for v in n)
                    if n[1] < 0:
                        n = tuple(-v for v in n)
                    mesh.tri(*pts, n)
        if stylized:
            material = stylized_road_material(self.path)
        elif over_imagery:
            material = PATH_OVER_IMAGERY if self.path else ASPHALT_OVER_IMAGERY
        else:
            material = PATH if self.path else ASPHALT
        part = mesh.part(material, "surface")
        return encode_glb([part]) if part else None


def road_width(props: dict, source: SourceRef, fid: str) -> tuple[float, dict]:
    measured = props.get("largeur_de_chaussee")
    if isinstance(measured, (int, float)) and measured > 0:
        return float(measured), prov("width_m", "observed", "largeur de chaussée BD TOPO",
                                     source, fid)
    nature = props.get("nature") or ""
    width = ROAD_WIDTH_BY_NATURE.get(nature, DEFAULT_ROAD_WIDTH_M)
    return width, prov("width_m", "estimated", f"largeur type pour « {nature or 'inconnue'} »",
                       None, fid)


def plan_roads(area: dict, collection: dict, bdtopo: SourceRef) -> tuple[list[RoadPlan], dict]:
    clip = aoi_box(area)
    origin = area["origin"]
    stats = {"features": 0, "kept": 0, "excluded": [], "width": {}, "bridges": 0}
    candidates = []
    for feature in collection.get("features") or []:
        stats["features"] += 1
        props = feature.get("properties") or {}
        fid = str(props.get("cleabs") or feature.get("id") or "")
        if not fid or not feature.get("geometry"):
            continue
        if props.get("fictif"):
            stats["excluded"].append({"id": fid, "reason": "tronçon fictif (continuité du réseau)"})
            continue
        level = str(props.get("position_par_rapport_au_sol") or "0")
        if level.lstrip("-").isdigit() and int(level) < 0:
            stats["excluded"].append({"id": fid, "reason": "souterrain (tunnel)"})
            continue
        width, width_prov = road_width(props, bdtopo, fid)
        if width <= 0:
            stats["excluded"].append({"id": fid, "reason": "liaison sans emprise"})
            continue
        line = to_local_2d(feature["geometry"], origin["e"], origin["n"])
        surface = line.buffer(width / 2, quad_segs=4).intersection(clip)
        if surface.is_empty or surface.area < 0.5:
            continue
        importance = str(props.get("importance") or "9")
        candidates.append((importance, -width, fid, surface, width, width_prov, props,
                           level.isdigit() and int(level) > 0))
    # Disjoint surfaces: the most important road keeps the overlap (no z-fighting).
    candidates.sort(key=lambda c: (c[0], c[1], c[2]))
    taken = None
    plans = []
    for importance, _, fid, surface, width, width_prov, props, bridge in candidates:
        own = surface if taken is None else surface.difference(taken)
        taken = surface if taken is None else unary_union([taken, surface])
        own = unary_union([p for p in _polygons(own) if p.area >= 0.05])
        if own.is_empty:
            continue
        stats["width"][width_prov["classification"]] = \
            stats["width"].get(width_prov["classification"], 0) + 1
        stats["bridges"] += int(bridge)
        nature = props.get("nature") or "Voie"
        name = props.get("nom_voie_ban_gauche") or props.get("nom_collaboratif_gauche")
        provenance = [
            prov("centerline", "observed", "axe du tronçon BD TOPO, découpé à la zone", bdtopo, fid),
            width_prov,
            prov("surface", "derived", "axe élargi de la demi-largeur, drapé sur le relief, "
                 "superpositions attribuées à la voie la plus importante", bdtopo, fid),
        ]
        if bridge:
            provenance.append(prov("elevation", "estimated",
                                   "pont posé sur le relief (ouvrage non modélisé en M6)", None, fid))
        plans.append(RoadPlan(
            entity_id=f"voie-{fid[-12:].lower()}", feature_id=fid, surface=own, width_m=width,
            path=nature in ("Sentier", "Chemin", "Escalier", "Piste cyclable"),
            components={
                "label": f"{nature}" + (f" — {name}" if name else ""),
                "collision": {"shape": "none"},
                "road": {"width_m": width, "nature": nature, "importance": importance,
                         "name": name, "bridge": bridge,
                         "pedestrian_access": props.get("acces_pieton")},
                "geo": {"source_feature_id": fid},
                "provenance": provenance,
            }))
    stats["kept"] = len(plans)
    plans.sort(key=lambda p: p.entity_id)
    return plans, stats


# ----------------------------------------------------------------------- spawn

def choose_spawn(area: dict, terrain: Terrain, buildings: list[BuildingPlan],
                 roads: list[RoadPlan]) -> dict:
    """A free point near the chosen place: on a road if possible, never in a building."""
    blocked = unary_union([shapely.transform(p, lambda pts, b=b: pts + [b.position[0], b.position[2]])
                           .buffer(0.8) for b in buildings for p in b.footprint]) \
        if buildings else Polygon()
    limit = area["radius_m"]
    origin = Point(0.0, 0.0)
    candidates: list[tuple[str, Point]] = []
    if roads:
        surface = unary_union([r.surface for r in roads]).buffer(-0.5)
        free = surface.difference(blocked) if not surface.is_empty else surface
        if not free.is_empty:
            candidates.append(("voie la plus proche", nearest_points(free, origin)[0]))
    candidates.append(("point choisi", origin))
    step = 2.0
    for ring in range(1, int(limit / step) + 1):
        for k in range(8 * ring):
            angle = 2 * math.pi * k / (8 * ring)
            candidates.append(("recherche autour du point",
                               Point(ring * step * math.cos(angle), ring * step * math.sin(angle))))
    for reason, point in candidates:
        if point.distance(origin) > limit or blocked.contains(point):
            continue
        x, z = point.x, point.y
        y = terrain.height_local(x, z)
        yaw = math.degrees(math.atan2(-x, -z)) if point.distance(origin) > 1.0 else 0.0
        return {"position": (round(x, 3), round(y + 0.02, 3), round(z, 3)), "reason": reason,
                "yaw_deg": round(yaw, 1)}
    raise BuildError("aucun point libre pour apparaître dans la zone")


def play_bounds(area: dict, terrain: Terrain) -> dict:
    half = area["size_m"] / 2
    low = min(terrain.heights) - terrain.h0
    high = max(terrain.heights) - terrain.h0
    return {"min": [-half, round(low - 20.0, 2), -half], "max": [half, round(high + 80.0, 2), half]}
