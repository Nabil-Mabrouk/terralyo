"""Real-building detail (D032): roofs, materials and openings from BD TOPO.

Pure functions (no I/O). Every choice keeps its provenance:
- roof rise: BD TOPO gives the eave (`altitude_minimale_toit`) and the ridge
  (`altitude_maximale_toit`). Their difference is the roof height (derived).
  When the eave altitude is missing it is the ground altitude plus `hauteur`
  (BD TOPO measures `hauteur` from the lowest ground point to the eave).
  The roof *shape* is not measured: a hipped roof reaching the ridge at the
  footprint's deepest point is assumed (estimated); a rise under 0.8 m is a
  flat roof (derived).
- materials: BD TOPO carries the land-registry codes (DGFiP fichiers fonciers,
  matched by IGN): walls 1 pierre, 2 meulière, 3 béton, 4 briques,
  5 aggloméré, 6 bois, 9 autres; roofs 1 tuiles, 2 ardoises, 3 zinc ou
  aluminium, 4 béton, 9 autres; 0 or empty: unknown. Two digits = two
  materials (the first one is drawn). Recorded for dwellings only: an empty
  code stays *unknown* and is drawn in a neutral colour, never guessed.
- openings: the floor count is observed; the window layout is fictional.
  Party walls (an adjoining footprint behind the wall) and walls cut at the
  area's edge get no window: derived from the footprints.

Material names `wf/<name>` match the M5 shared PBR library; each GLB keeps its
own fallback colour, so it stays readable without the library. UVs are
metric (1 UV = 1 m) like the library's textures expect.

With the aerial photograph (BD ORTHO), every roof except simplified volumes
is textured with its own crop of the photograph, taken where the roof really
appears: the buildings' lean is measured on the photograph (geo/imagery.py).
"""

import hashlib

import math
from dataclasses import dataclass

import shapely
from shapely.affinity import translate
from shapely.geometry import MultiPoint, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import polylabel
from shapely.strtree import STRtree

from app.domain.worldfactory.generators.glb import Material, MeshPart, encode_glb
from app.domain.worldfactory.geo import facade
from app.domain.worldfactory.geo.build import (
    WALL_SINK_M, BuildingPlan, SourceRef, Terrain, prov, short_hash)
from app.domain.worldfactory.geo.imagery import (
    MIN_HEIGHT_M, SAMPLE_M, Lean, Photo, RoofCrop, estimate_lean, roof_crop)

DETAIL_VERSION = "1.2.0"
FLAT_RISE_M = 0.8  # below this, the measured roof is treated as flat
MAX_RISE_M = 15.0
MAX_PITCH = math.tan(math.radians(60))  # rise / depth cap (bad roof altitudes)
BAY_M = 3.0  # one window per 3 m of facade and per floor (fictional layout)
WINDOW_W, WINDOW_H, SILL_M = 1.1, 1.45, 0.9
SHOP_H = 2.8
MIN_WINDOW_WALL_M = 2.2
PANE_OFFSET_M = 0.03  # windows sit just outside the wall plane
PARTY_PROBE_M = 0.5  # an adjoining footprint this close behind a wall: party wall

FALLBACK_WALL = Material((0.62, 0.58, 0.50, 1.0), roughness=0.9, name="geo-facade-unknown")
FALLBACK_ROOF = Material((0.30, 0.28, 0.27, 1.0), roughness=0.85, name="geo-roof-unknown")
FLAT_ROOF = Material((0.36, 0.34, 0.33, 1.0), roughness=0.85, name="geo-roof-flat")
GLASS = Material((0.02, 0.025, 0.03, 1.0), roughness=0.1, name="wf/glass")
LIGHT_WALL = Material((0.62, 0.64, 0.66, 1.0), roughness=0.8, name="geo-light-structure")


def roof_photo_material(jpeg: bytes) -> Material:
    """The roof as photographed from the air (IGN BD ORTHO), unaltered colours."""
    return Material((1.0, 1.0, 1.0, 1.0), roughness=0.9, name="geo-roof-photo", texture=jpeg)

# Land-registry codes (fichiers fonciers, `dmatgm` / `dmatto`).
WALL_MATERIALS = {
    "1": ("pierre", Material((0.55, 0.48, 0.36, 1.0), 0.9, name="wf/stone-limestone")),
    "2": ("meulière", Material((0.46, 0.34, 0.22, 1.0), 0.95, name="wf/stone-limestone")),
    "3": ("béton", Material((0.45, 0.45, 0.43, 1.0), 0.9, name="wf/plaster-grey")),
    "4": ("briques", Material((0.45, 0.17, 0.09, 1.0), 0.9, name="wf/brick-red")),
    "5": ("aggloméré (enduit)", Material((0.60, 0.55, 0.45, 1.0), 0.9, name="wf/plaster-cream")),
    "6": ("bois", Material((0.30, 0.18, 0.09, 1.0), 0.8, name="wf/wood-door")),
    "9": ("autres", None),
}
ROOF_MATERIALS = {
    "1": ("tuiles", Material((0.42, 0.13, 0.07, 1.0), 0.8, name="wf/roof-tiles")),
    "2": ("ardoises", Material((0.12, 0.13, 0.15, 1.0), 0.6, name="wf/slate")),
    "3": ("zinc ou aluminium", Material((0.36, 0.38, 0.40, 1.0), 0.4, 0.8, name="geo-zinc")),
    "4": ("béton", Material((0.45, 0.45, 0.43, 1.0), 0.9, name="wf/plaster-grey")),
    "9": ("autres", None),
}
# BD TOPO natures whose real shape is not a storeyed building (towers, monuments,
# arenas...): the source gives footprint x height only, so they stay simplified
# volumes, announced as such: no invented floors, windows or facade.
SIMPLIFIED_NATURES = {
    "Tour, donjon", "Monument", "Arc de triomphe", "Arène ou théâtre antique", "Silo",
    "Moulin à vent", "Fort, blockhaus, casemate", "Tribune", "Eglise", "Église", "Chapelle",
    "Serre",
}
LAND_REGISTRY = ("codes des fichiers fonciers (DGFiP) appariés par l'IGN dans la BD TOPO ; "
                 "renseignés pour les locaux d'habitation seulement")


def _number(value) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def material_from_code(code, table: dict, field_name: str, source: SourceRef, fid: str,
                       fallback: Material) -> tuple[Material, str | None, dict]:
    """(material drawn, label or None, provenance) for a land-registry code."""
    digits = [d for d in str(code or "").strip() if d.isdigit() and d != "0"]
    known = [d for d in digits if d in table]
    if not known:
        what = "code vide" if not str(code or "").strip() else f"code {code} indéterminé"
        return fallback, None, prov(field_name, "unknown",
                                    f"{what} : teinte neutre (non devinée)", source, fid)
    labels = [table[d][0] for d in known]
    material = table[known[0]][1] or fallback
    method = f"code {code} = {' + '.join(labels)} ; {LAND_REGISTRY}"
    if len(known) > 1:
        method += f" ; seul « {labels[0]} » est dessiné"
    return material, " + ".join(labels), prov(field_name, "observed", method, source, fid)


@dataclass
class RoofSpec:
    eave_m: float  # wall height above the building's base
    rise_m: float  # 0 for a flat roof
    provenance: list[dict]


def roof_spec(plan: BuildingPlan, source: SourceRef) -> RoofSpec:
    a = plan.attributes
    fid = plan.feature_id
    eave = plan.height_m
    hauteur = _number(a.get("hauteur"))
    ground = _number(a.get("altitude_minimale_sol"))
    eave_alt = _number(a.get("altitude_minimale_toit"))
    ridge_alt = _number(a.get("altitude_maximale_toit"))
    if hauteur is None or hauteur <= 0:
        # The wall height already reaches the top (or is a guess): no roof volume on top.
        return RoofSpec(eave, 0.0, [
            prov("roof_height_m", "unknown", "hauteur à la gouttière non mesurée : toit plat au "
                 "sommet du volume", source, fid),
            prov("roof_shape", "estimated", "toit plat (hauteur de toiture inconnue)", None, fid)])
    if ridge_alt is None:
        return RoofSpec(eave, 0.0, [
            prov("roof_height_m", "unknown", "altitude du faîtage absente de la BD TOPO",
                 source, fid),
            prov("roof_shape", "estimated", "toit plat (hauteur de toiture inconnue)", None, fid)])
    if eave_alt is not None:
        rise = ridge_alt - eave_alt
        how = "altitude maximale − altitude minimale du toit (BD TOPO)"
    elif ground is not None:
        rise = ridge_alt - (ground + hauteur)
        how = ("altitude maximale du toit − (altitude minimale du sol + hauteur à la gouttière) "
               "(BD TOPO)")
    else:
        return RoofSpec(eave, 0.0, [
            prov("roof_height_m", "unknown", "altitude de la gouttière inconnue", source, fid),
            prov("roof_shape", "estimated", "toit plat (hauteur de toiture inconnue)", None, fid)])
    depth = max(_depth(p) for p in (plan.outline or plan.footprint))
    cap = min(MAX_RISE_M, depth * MAX_PITCH)
    if rise < FLAT_RISE_M:
        return RoofSpec(eave, 0.0, [
            prov("roof_height_m", "derived", f"{max(rise, 0.0):.2f} m : {how}", source, fid),
            prov("roof_shape", "derived", f"toit plat : moins de {FLAT_RISE_M:g} m entre "
                 "gouttière et faîtage", source, fid)])
    note = ""
    measured = rise
    if rise > cap:
        note = f" ; ramenée à {cap:.1f} m (pente maximale 60°, possible cheminée ou erreur)"
        rise = cap
    return RoofSpec(eave, round(rise, 2), [
        prov("roof_height_m", "derived", f"{measured:.2f} m : {how}{note}", source, fid),
        prov("roof_shape", "estimated", "toit à pans en croupe supposé, faîtage au cœur de "
             "l'emprise : forme non mesurée", None, fid)])


def _depth(polygon: Polygon) -> float:
    """Largest distance from the inside of the footprint to its outline."""
    if polygon.area <= 0:
        return 0.0
    pole = polylabel(polygon, tolerance=0.05)
    return max(polygon.boundary.distance(pole), 0.05)


class _Mesh:
    """Triangles with metric UVs; winding follows the given normal (glTF: CCW = front)."""

    def __init__(self) -> None:
        self.positions: list[float] = []
        self.normals: list[float] = []
        self.uvs: list[float] = []
        self.indices: list[int] = []

    def tri(self, points, uvs, normal) -> None:
        p0, p1, p2 = points
        u0, u1, u2 = uvs
        ux, uy, uz = (p1[i] - p0[i] for i in range(3))
        vx, vy, vz = (p2[i] - p0[i] for i in range(3))
        cross = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
        if abs(cross[0]) + abs(cross[1]) + abs(cross[2]) < 1e-10:
            return
        if sum(cross[i] * normal[i] for i in range(3)) < 0:
            p1, p2, u1, u2 = p2, p1, u2, u1
        base = len(self.positions) // 3
        for p, uv in ((p0, u0), (p1, u1), (p2, u2)):
            self.positions.extend(round(v, 4) for v in p)
            self.normals.extend(round(v, 5) for v in normal)
            self.uvs.extend(round(v, 4) for v in uv)
        self.indices.extend((base, base + 1, base + 2))

    def quad(self, a0, b0, b1, a1, ua, ub, v0, v1, normal) -> None:
        self.tri((a0, b0, b1), ((ua, v0), (ub, v0), (ub, v1)), normal)
        self.tri((a0, b1, a1), ((ua, v0), (ub, v1), (ua, v1)), normal)

    def part(self, material: Material, name: str) -> MeshPart | None:
        if not self.indices:
            return None
        return MeshPart(self.positions, self.normals, self.indices, material, name, self.uvs)


def _roof_triangles(polygon: Polygon, eave: float, rise: float, whole: Polygon | None = None):
    """(points, normal) of a roof over `polygon`: z = eave + rise * min(1, d / depth).

    d is the distance to the outline (courtyards included), so a long block
    gets a ridge along its middle, a square a pyramid, a courtyard building a
    roof sloping both ways. Delaunay triangles over a sample grid are clipped
    to the footprint: the pieces cover it exactly, without gaps or overlaps.
    `whole` is the unclipped footprint of a building cut at the area's edge:
    the slopes follow the real building, not the cut.
    """
    if rise <= 0:
        for t in shapely.constrained_delaunay_triangles(polygon).geoms:
            yield [(x, eave, z) for x, z in list(t.exterior.coords)[:3]], (0.0, 1.0, 0.0)
        return
    shape_ = whole if whole is not None else polygon
    depth = _depth(shape_)
    step = min(max(_depth(polygon) / 4, 0.4), 1.5)
    outline = shapely.segmentize(polygon, step)
    points = [c for ring in [outline.exterior, *outline.interiors] for c in ring.coords]
    minx, minz, maxx, maxz = polygon.bounds
    inner = polygon.buffer(-step * 0.3)
    nx, nz = int((maxx - minx) / step) + 1, int((maxz - minz) / step) + 1
    grid = [(minx + i * step, minz + j * step) for i in range(nx + 1) for j in range(nz + 1)]
    if not inner.is_empty:
        grid = [p for p, ok in zip(grid, shapely.contains_xy(inner, [g[0] for g in grid],
                                                             [g[1] for g in grid])) if ok]
        points += grid
    pole = polylabel(polygon, tolerance=0.05)
    points.append((pole.x, pole.y))
    boundary = shape_.boundary

    def height(x: float, z: float) -> float:
        d = boundary.distance(Point(x, z))
        return eave + rise * min(1.0, d / depth)

    cache: dict[tuple[float, float], float] = {}
    for tri in shapely.delaunay_triangles(MultiPoint(points)).geoms:
        piece = tri.intersection(polygon)
        if piece.is_empty or piece.area < 1e-6:
            continue
        pieces = [piece] if isinstance(piece, Polygon) else [
            g for g in getattr(piece, "geoms", []) if isinstance(g, Polygon)]
        for part in pieces:
            triangles = ([part] if len(part.exterior.coords) == 4 and not part.interiors
                         else list(shapely.constrained_delaunay_triangles(part).geoms))
            for t in triangles:
                coords = list(t.exterior.coords)[:3]
                pts = []
                for x, z in coords:
                    key = (round(x, 4), round(z, 4))
                    if key not in cache:
                        cache[key] = height(x, z)
                    pts.append((x, cache[key], z))
                (ax, ay, az), (bx, by, bz), (cx, cy, cz) = pts
                n = ((by - ay) * (cz - az) - (bz - az) * (cy - ay),
                     (bz - az) * (cx - ax) - (bx - ax) * (cz - az),
                     (bx - ax) * (cy - ay) - (by - ay) * (cx - ax))
                if n[1] < 0:
                    n = (-n[0], -n[1], -n[2])
                length = math.sqrt(sum(v * v for v in n))
                if length < 1e-10:
                    continue
                yield pts, tuple(v / length for v in n)


@dataclass
class Wall:
    a: tuple[float, float]
    b: tuple[float, float]
    normal: tuple[float, float, float]
    ground_y: float  # terrain under the wall's middle, building frame
    party: bool  # adjoining footprint behind: no opening
    edge: bool  # cut at the area's edge: no opening


@dataclass
class DetailPlan:
    entity_id: str
    feature_id: str
    footprint: list[Polygon]
    outline: list[Polygon]
    roof: RoofSpec
    walls: list[Wall]
    floors: int
    shop: bool
    wall_material: Material
    roof_material: Material
    light: bool
    components: dict
    params: dict
    # Aerial photograph on the roof: the crop, the building's (e, n) offset of
    # its local frame (x east, z south) and the lean that shifts each roof point.
    roof_photo: RoofCrop | None = None
    frame: tuple[float, float] = (0.0, 0.0)
    lean: Lean | None = None
    # Stylised render: facade kit pieces and the game palette instead of panes.
    look: "facade.Look | None" = None
    door_wall: int | None = None
    roof_class: str | None = None
    kit_pieces: dict | None = None

    def _roof_uv(self, x: float, y: float, z: float) -> tuple[float, float]:
        if self.roof_photo is None or self.lean is None:
            return (x, z)  # metric
        de, dn = self.lean.shift(y)
        return self.roof_photo.uv(self.frame[0] + x + de, self.frame[1] - z + dn)

    def glb(self) -> bytes:
        walls, roof, glass = _Mesh(), _Mesh(), _Mesh()
        top = self.roof.eave_m
        rise = self.roof.rise_m
        for polygon in self.footprint:
            polygon = orient(polygon, sign=1.0)
            whole = next((o for o in self.outline
                          if o.contains(polygon.representative_point())), None)
            gable = None
            if whole is not None and rise > 0:
                # Cut at the area's edge: the wall there rises to the roof's profile.
                depth, boundary = _depth(whole), whole.boundary

                def gable(x: float, z: float) -> float:
                    return top + rise * min(1.0, boundary.distance(Point(x, z)) / depth)
            for ring in [polygon.exterior, *polygon.interiors]:
                coords = list(ring.coords)
                run = 0.0
                for (ax, az), (bx, bz) in zip(coords, coords[1:]):
                    length = math.hypot(bx - ax, bz - az)
                    if length < 1e-6:
                        continue
                    normal = ((bz - az) / length, 0.0, -(bx - ax) / length)
                    pieces = 1 if gable is None else max(1, math.ceil(length / 0.5))
                    for k in range(pieces):
                        t0, t1 = k / pieces, (k + 1) / pieces
                        x0, z0 = ax + (bx - ax) * t0, az + (bz - az) * t0
                        x1, z1 = ax + (bx - ax) * t1, az + (bz - az) * t1
                        y0 = top if gable is None else gable(x0, z0)
                        y1 = top if gable is None else gable(x1, z1)
                        u0, u1 = run + length * t0, run + length * t1
                        walls.tri(((x0, -WALL_SINK_M, z0), (x1, -WALL_SINK_M, z1), (x1, y1, z1)),
                                  ((u0, -WALL_SINK_M), (u1, -WALL_SINK_M), (u1, y1)), normal)
                        walls.tri(((x0, -WALL_SINK_M, z0), (x1, y1, z1), (x0, y0, z0)),
                                  ((u0, -WALL_SINK_M), (u1, y1), (u0, y0)), normal)
                    run += length
            for points, normal in _roof_triangles(polygon, top, rise, whole):
                roof.tri(points, [self._roof_uv(*p) for p in points], normal)
        wall_material = LIGHT_WALL if self.light else self.wall_material
        roof_material = self.roof_material if self.roof.rise_m > 0 or \
            self.roof_material is not FALLBACK_ROOF else FLAT_ROOF
        if self.roof_photo is not None:
            roof_material = roof_photo_material(self.roof_photo.jpeg)
        extra: list[MeshPart] = []
        if self.look is not None:
            kit = facade.load_kit()
            open_walls = [(math.hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]),
                           (top - w.ground_y) / max(1, self.floors))
                          for w in self.walls if not (w.party or w.edge)]
            assembly = facade.Assembly(kit, facade.within_budget(
                self.look, kit, open_walls, self.floors, BAY_M))
            for index, wall in enumerate([] if self.light else self.walls):
                if not (wall.party or wall.edge):
                    facade.dress_wall(assembly, wall.a, wall.b, wall.ground_y, top, self.floors,
                                      self.shop, index == self.door_wall, BAY_M)
            extra = assembly.parts()
            self.kit_pieces = dict(assembly.pieces)
            if not self.light:
                wall_material = self.look.wall_material
            roof_material = facade.stylized_material(
                "geo-roof-stylized", facade.ROOFS[self.roof_class or "toit plat"],
                0.4 if self.roof_class == "zinc" else 0.85,
                0.5 if self.roof_class == "zinc" else 0.0)
        else:
            for wall in [] if self.light else self.walls:
                _openings(glass, wall, top, self.floors, self.shop)
        parts = [p for p in (walls.part(wall_material, "walls"), roof.part(roof_material, "roof"),
                             glass.part(GLASS, "openings")) if p]
        return encode_glb(parts + extra)


def _openings(mesh: _Mesh, wall: Wall, top: float, floors: int, shop: bool) -> None:
    if wall.party or wall.edge or floors <= 0:
        return
    (ax, az), (bx, bz) = wall.a, wall.b
    length = math.hypot(bx - ax, bz - az)
    if length < MIN_WINDOW_WALL_M:
        return
    ux, uz = (bx - ax) / length, (bz - az) / length
    nx, _, nz = wall.normal
    storey = (top - wall.ground_y) / floors
    if storey < 2.2:
        return  # walls lower than a storey on this side (slope, low annex)
    bays = max(1, int(length / BAY_M))
    pitch = length / bays

    def pane(s0: float, s1: float, y0: float, y1: float) -> None:
        p = [(ax + ux * s + nx * PANE_OFFSET_M, y, az + uz * s + nz * PANE_OFFSET_M)
             for s, y in ((s0, y0), (s1, y0), (s1, y1), (s0, y1))]
        mesh.quad(p[0], p[1], p[2], p[3], s0, s1, y0, y1, wall.normal)

    for floor in range(floors):
        base = wall.ground_y + floor * storey
        if floor == 0 and shop:
            margin = min(0.4, pitch * 0.15)
            for k in range(bays):
                y1 = base + min(SHOP_H, storey - 0.4)
                pane(k * pitch + margin, (k + 1) * pitch - margin, base + 0.1, y1)
            continue
        sill = base + min(SILL_M, storey * 0.3)
        head = min(sill + WINDOW_H, base + storey - 0.35, top - 0.3)
        if head - sill < 0.6:
            continue
        width = min(WINDOW_W, pitch * 0.6)
        for k in range(bays):
            centre = (k + 0.5) * pitch
            pane(centre - width / 2, centre + width / 2, sill, head)


def _nested(plan: BuildingPlan, world_polys: list, owners: list, tree) -> bool:
    """True when another footprint overlaps this one (stacked parts of one structure)."""
    if tree is None:
        return False
    cx, _, cz = plan.position
    for polygon in plan.footprint:
        mine = translate(polygon, cx, cz)
        for index in tree.query(mine):
            other = world_polys[int(index)]
            if owners[int(index)] != plan.entity_id and mine.intersection(other).area > 1.0:
                return True
    return False


def plan_details(area: dict, plans: list[BuildingPlan], terrain: Terrain,
                 bdtopo: SourceRef, photo: Photo | None = None,
                 photo_source: SourceRef | None = None,
                 style: str = "photo") -> tuple[list[DetailPlan], dict]:
    """Detail every extruded building; stats count each provenance class.

    With `photo` (the aerial photograph of the area), roofs are textured with it,
    or, in the stylised render, coloured from it in the game palette. The
    stylised render dresses the walls with the facade kit (geo/facade.py)."""
    stylized = style == "stylized"
    half = area["size_m"] / 2
    world_polys, owners = [], []
    for plan in plans:
        cx, _, cz = plan.position
        for polygon in plan.footprint:
            world_polys.append(translate(polygon, cx, cz))
            owners.append(plan.entity_id)
    tree = STRtree(world_polys) if world_polys else None
    stats: dict = {"buildings": 0, "roof": {}, "wall_material": {}, "roof_material": {},
                   "floors": {}, "openings_walls": 0, "party_walls": 0}
    details: list[DetailPlan] = []
    for plan in plans:
        a = plan.attributes
        fid = plan.feature_id
        cx, base, cz = plan.position
        roof = roof_spec(plan, bdtopo)
        wall_material, wall_label, wall_prov = material_from_code(
            a.get("materiaux_des_murs"), WALL_MATERIALS, "wall_material", bdtopo, fid,
            FALLBACK_WALL)
        roof_material, roof_label, roof_prov = material_from_code(
            a.get("materiaux_de_la_toiture"), ROOF_MATERIALS, "roof_material", bdtopo, fid,
            FALLBACK_ROOF)
        nature = str(a.get("nature") or "")
        simplified = nature in SIMPLIFIED_NATURES
        floors_value = a.get("nombre_d_etages")
        if simplified:
            floors = 0
            floors_prov = prov("floors", "unknown",
                               f"nature « {nature} » : pas d'étages décrits par la source",
                               bdtopo, fid)
        elif isinstance(floors_value, int) and floors_value > 0:
            floors = floors_value
            floors_prov = prov("floors", "observed", f"{floors} étage(s) (BD TOPO)", bdtopo, fid)
        else:
            floors = max(1, int(roof.eave_m / 3.0))
            floors_prov = prov("floors", "estimated",
                               f"{floors} étage(s) : hauteur à la gouttière ÷ 3 m (hypothèse)",
                               None, fid)
        usages = {str(a.get("usage_1") or ""), str(a.get("usage_2") or "")}
        shop = "Commercial et services" in usages and not simplified
        walls: list[Wall] = []
        for polygon in plan.footprint:
            polygon = orient(polygon, sign=1.0)
            for ring in [polygon.exterior, *polygon.interiors]:
                coords = list(ring.coords)
                for (ax, az), (bx, bz) in zip(coords, coords[1:]):
                    length = math.hypot(bx - ax, bz - az)
                    if length < 1e-6:
                        continue
                    normal = ((bz - az) / length, 0.0, -(bx - ax) / length)
                    mx, mz = (ax + bx) / 2 + cx, (az + bz) / 2 + cz
                    probe = Point(mx + normal[0] * PARTY_PROBE_M, mz + normal[2] * PARTY_PROBE_M)
                    party = False
                    if tree is not None:
                        for index in tree.query(probe):
                            if owners[int(index)] != plan.entity_id and \
                                    world_polys[int(index)].distance(probe) < 1e-6:
                                party = True
                                break
                    on_edge = (abs(abs(mx) - half) < 0.05 and abs(ax - bx) < 0.05) or \
                              (abs(abs(mz) - half) < 0.05 and abs(az - bz) < 0.05)
                    ground = terrain.height_local(mx, mz) - base
                    walls.append(Wall((ax, az), (bx, bz), normal, round(ground, 3), party, on_edge))
        open_walls = sum(1 for w in walls if not (w.party or w.edge))
        party_walls = sum(1 for w in walls if w.party)
        stats["buildings"] += 1
        stats["openings_walls"] += open_walls
        stats["party_walls"] += party_walls
        for bucket, record in (("roof", roof.provenance[0]), ("wall_material", wall_prov),
                               ("roof_material", roof_prov), ("floors", floors_prov)):
            key = record["classification"]
            stats[bucket][key] = stats[bucket].get(key, 0) + 1
        nested = _nested(plan, world_polys, owners, tree)
        if simplified:
            facade_prov = prov(
                "facade", "unknown",
                f"forme réelle non décrite par la source (nature « {nature} ») : volume "
                "simplifié, emprise × hauteur, sans façade ni ouverture inventées"
                + (" ; emprises emboîtées d'une même structure, empilées en blocs pleins"
                   if nested else ""), bdtopo, fid)
        else:
            facade_prov = prov(
                "facade", "fictional",
                f"fenêtres disposées régulièrement ({BAY_M:g} m de travée) sur {floors} niveau(x)"
                + (", vitrines au rez-de-chaussée (usage commercial BD TOPO)" if shop else "")
                + f" ; {party_walls} mur(s) mitoyen(s) aveugle(s), déduits des emprises voisines",
                None, fid)
        look, door_wall = None, None
        if stylized:
            look = facade.look(fid, a.get("materiaux_des_murs"),
                               area["origin"]["n"] - cz, floors)
            if not simplified:
                facade_prov = prov(
                    "facade", "fictional",
                    f"façade de jeu assemblée avec le kit Blender ({BAY_M:g} m de travée, "
                    f"{floors} niveau(x), "
                    + ("vitrines à store au rez-de-chaussée (usage commercial BD TOPO), "
                       if shop else "une porte sur le plus long mur ouvert, ")
                    + f"couleurs de la palette « {look.region} ») ; {party_walls} mur(s) "
                    "mitoyen(s) aveugle(s), déduits des emprises voisines", None, fid)
                lengths = [(math.hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]), i)
                           for i, w in enumerate(walls) if not (w.party or w.edge)]
                door_wall = max(lengths)[1] if lengths else None
        if simplified:
            stats["simplified"] = stats.get("simplified", 0) + 1
        provenance = [p for p in plan.components["provenance"]
                      if p["field"] not in ("roof_shape", "facade")]
        provenance += [*roof.provenance, wall_prov, roof_prov, floors_prov, facade_prov]
        components = {
            **plan.components,
            **({"label": f"{nature} — volume simplifié"} if simplified else {}),
            "provenance": provenance,
            "detail": {
                "simplified": simplified,
                "generator": f"terralyo.geo.detail@{DETAIL_VERSION}",
                "roof": "hip" if roof.rise_m > 0 else "flat",
                "eave_m": roof.eave_m, "roof_rise_m": roof.rise_m,
                "wall_material": wall_label, "roof_material": roof_label,
                "floors": floors, "shopfront": shop,
                "open_walls": open_walls, "party_walls": party_walls,
            },
        }
        params = {**plan.params, "detail": DETAIL_VERSION, "eave_m": roof.eave_m,
                  "rise_m": roof.rise_m, "wall": wall_material.name,
                  "roof": roof_material.name, "floors": floors, "shop": shop,
                  "walls": short_hash([[w.ground_y, w.party, w.edge] for w in walls]),
                  "outline": short_hash([list(map(list, o.exterior.coords)) for o in plan.outline])
                  if plan.outline else None,
                  **({"simplified": True} if simplified else {}),
                  **({"style": "stylized", "kit": facade.load_kit().sha256[:16],
                      "facade": facade.FACADE_VERSION,
                      "look": [look.wall, look.shutter, look.awning, look.window]}
                     if look is not None else {})}
        details.append(DetailPlan(
            entity_id=plan.entity_id, feature_id=fid, footprint=plan.footprint,
            outline=plan.outline, roof=roof,
            walls=walls, floors=floors, shop=shop, wall_material=wall_material,
            roof_material=roof_material, light=plan.light, components=components,
            params=params, look=look, door_wall=door_wall,
            roof_class=_roof_code_class(a.get("materiaux_de_la_toiture")) if stylized else None))
    if photo is not None:
        _photograph_roofs(area, plans, details, photo, photo_source, stats)
    if stylized:
        _stylize_roofs(details, area, stats)
    return details, stats


def _roof_code_class(code) -> str | None:
    digits = [d for d in str(code or "") if d.isdigit() and d != "0"]
    return facade.ROOF_CODES.get(digits[0]) if digits else None


def _stylize_roofs(details: list[DetailPlan], area: dict, stats: dict) -> None:
    """Stylised roofs: land-registry code first, else the photographed colour, else a
    regional default. The photo crop is only used to read a colour."""
    stats["roof_style"] = {}
    for d in details:
        fid = d.feature_id
        crop, d.roof_photo = d.roof_photo, None
        if d.roof_class is not None:
            how = ("matériau de toiture du cadastre (BD TOPO) dessiné dans la palette du jeu",
                   "derived")
        elif crop is not None:
            colour = _crop_colour(crop.jpeg)
            d.roof_class = facade.roof_class(colour)
            how = (f"couleur relevée sur la photographie aérienne (sRGB {colour[0]}, {colour[1]}, "
                   f"{colour[2]}), ramenée à la teinte « {d.roof_class} » de la palette du jeu",
                   "derived")
        else:
            south = area["origin"]["n"] < facade.SOUTH_N
            d.roof_class = ("tuiles" if south else "ardoises") if d.roof.rise_m > 0 \
                else "toit plat"
            how = (f"teinte régionale par défaut (« {d.roof_class} ») : ni cadastre ni photo",
                   "fictional")
        stats["roof_style"][d.roof_class] = stats["roof_style"].get(d.roof_class, 0) + 1
        d.params = {k: v for k, v in d.params.items() if k != "roof_photo"}
        d.params["roof_style"] = d.roof_class
        d.components["detail"] = {k: v for k, v in d.components["detail"].items()
                                  if k != "roof_photo"}
        d.components["detail"]["roof_style"] = d.roof_class
        d.components["provenance"] = [
            p for p in d.components["provenance"] if p["field"] != "roof_appearance"
        ] + [prov("roof_appearance", how[1], how[0], None, fid)]
    stats.pop("roof_photo", None)


def _crop_colour(jpeg: bytes) -> tuple[int, int, int]:
    """Median colour of the middle half of a roof crop (the margins show the street)."""
    import io

    from PIL import Image, ImageStat
    image = Image.open(io.BytesIO(jpeg)).convert("RGB")
    w, h = image.size
    inner = image.crop((w // 4, h // 4, max(w // 4 + 1, 3 * w // 4), max(h // 4 + 1, 3 * h // 4)))
    r, g, b = ImageStat.Stat(inner).median
    return int(r), int(g), int(b)


def _photograph_roofs(area: dict, plans: list[BuildingPlan], details: list[DetailPlan],
                      photo: Photo, source: SourceRef | None, stats: dict) -> None:
    """Measure the lean once, then give every roof its crop of the photograph."""
    origin_e, origin_n = area["origin"]["e"], area["origin"]["n"]
    positions = {p.entity_id: p.position for p in plans}

    def frame(detail: DetailPlan) -> tuple[float, float]:
        cx, _, cz = positions[detail.entity_id]
        return origin_e + cx, origin_n - cz

    samples: list[tuple[float, float, float]] = []
    for d in details:
        if d.components["detail"]["simplified"] or d.light or d.roof.eave_m < MIN_HEIGHT_M:
            continue
        fe, fn = frame(d)
        for wall in d.walls:
            if wall.party or wall.edge:
                continue
            (ax, az), (bx, bz) = wall.a, wall.b
            count = max(1, int(math.hypot(bx - ax, bz - az) / SAMPLE_M))
            for i in range(count):
                t = (i + 0.5) / count
                samples.append((fe + ax + (bx - ax) * t, fn - (az + (bz - az) * t),
                                d.roof.eave_m))
    lean = estimate_lean(photo, samples)
    stats["lean"] = {"ke": lean.ke, "kn": lean.kn, "gain": lean.gain, "points": lean.points,
                     "measured": lean.measured, "degrees": round(lean.degrees, 1)}
    stats["roof_photo"] = 0
    for d in details:
        if d.components["detail"]["simplified"]:
            continue  # a tower's top on the photograph is not a roof
        fe, fn = frame(d)
        corners = [(fe + x, fn - z) for polygon in d.footprint
                   for x, z in polygon.exterior.coords]
        top = d.roof.eave_m + d.roof.rise_m
        crop = roof_crop(photo, [(e, n, h) for e, n in corners for h in (d.roof.eave_m, top)],
                         lean)
        if crop is None:
            continue
        d.roof_photo, d.frame, d.lean = crop, (fe, fn), lean
        stats["roof_photo"] += 1
        d.params = {**d.params, "roof_photo": hashlib.sha256(crop.jpeg).hexdigest()[:16],
                    "lean": [lean.ke, lean.kn]}
        d.components["detail"] = {**d.components["detail"], "roof_photo": True}
        d.components["provenance"] = [*d.components["provenance"], prov(
            "roof_appearance", "observed",
            "photographie aérienne BD ORTHO du toit ; " + lean.describe(), source,
            d.feature_id)]
