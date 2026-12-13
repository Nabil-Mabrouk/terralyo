"""Parametric town house (French small-town vocabulary).

Authored in runtime coordinates: origin at the footprint centre on the
ground, front facade facing +X (the street), facade length along Z. Floors
of ~3 m, regular bays, recessed windows with white frames, mullion and
transom, stone sills, open shutters, optional wrought-iron rails, a recessed
wooden door (front, ground floor), shopfronts if requested, stone plinth,
string courses, a cornice, a gable or hip roof with overhang and a chimney.

The report gives what the platform needs without parsing geometry: metric
bounds, triangle count, materials, the collision box (walls only — the roof
is out of reach) and the door position for the QA door-clearance rule.
"""

import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mathutils import Matrix  # noqa: E402

import _wf  # noqa: E402

params, out = _wf.parse_args()
_wf.reset_scene()
rng = random.Random(int(params["seed"]))
W = float(params["width_m"])   # along X (perpendicular to the street)
D = float(params["depth_m"])   # along Z (facade length on the street)
H = float(params["height_m"])  # eaves height
ROOF = params["roof"]
STYLE = params["style"]

WALL = _wf.lib(f"wf/{STYLE['wall']}")
STONE = _wf.lib("wf/stone-limestone")
FRAME = _wf.lib("wf/paint-white")
GLASS = _wf.lib("wf/glass")
DOOR = _wf.lib("wf/wood-door")
IRON = _wf.lib("wf/metal-dark")
ROOF_MAT = _wf.lib("wf/roof-tiles" if ROOF["type"] == "gable" else "wf/slate")
CHIMNEY = _wf.lib("wf/brick-red")
SHUTTER = None if STYLE["shutters"] == "none" else _wf.lib(f"wf/{STYLE['shutters']}")

floors = max(1, round(H / 3.1))
floor_h = H / floors
REVEAL = 0.2
PLINTH_H = 0.6
kit = _wf.MeshKit(runtime=True)
door_info: dict = {}


class Facade:
    """A wall plane: origin `o`, horizontal unit `u`, outward normal `n` (runtime)."""

    def __init__(self, name, origin, u, normal, length):
        self.name, self.o, self.u, self.n, self.length = name, origin, u, normal, length

    def point(self, s, y, d=0.0):
        """Wall coordinate s (along u), height y, d outward along the normal."""
        return tuple(self.o[i] + self.u[i] * s + self.n[i] * d + (y if i == 1 else 0.0)
                     for i in range(3))

    def box(self, s0, s1, y0, y1, d0, d1, material):
        """Box between wall coordinates [s0,s1]×[y0,y1]×[d0,d1] (d outward)."""
        corners = [self.point(s, y, d) for s in (s0, s1) for y in (y0, y1) for d in (d0, d1)]
        lo = [min(c[i] for c in corners) for i in range(3)]
        hi = [max(c[i] for c in corners) for i in range(3)]
        kit.box([(a + b) / 2 for a, b in zip(lo, hi)], [b - a for a, b in zip(lo, hi)], material)

    def quad(self, s0, s1, y0, y1, d, material, inward=False):
        pts = [self.point(s0, y0, d), self.point(s1, y0, d), self.point(s1, y1, d),
               self.point(s0, y1, d)]
        kit.quad(pts[::-1] if inward else pts, material)


def bays(length: float) -> list[tuple[float, float]]:
    margin = 0.7
    count = max(1, int((length - 2 * margin) // 2.7))
    width = (length - 2 * margin) / count
    return [(margin + i * width, margin + (i + 1) * width) for i in range(count)]


def opening(f: Facade, s0, s1, y0, y1, *, kind: str):
    """Recessed opening: reveal faces, then window / shop glass / door at the back."""
    f.quad(s0, s1, y0, y1, -REVEAL, GLASS if kind != "door" else DOOR)
    # reveal (4 faces looking into the opening)
    corners = [(s0, y0), (s1, y0), (s1, y1), (s0, y1)]
    for (a_s, a_y), (b_s, b_y) in zip(corners, corners[1:] + corners[:1]):
        pts = [f.point(a_s, a_y, 0.0), f.point(b_s, b_y, 0.0), f.point(b_s, b_y, -REVEAL),
               f.point(a_s, a_y, -REVEAL)]
        kit.quad(pts, STONE if kind == "door" else WALL)
    if kind == "door":
        return
    frame = IRON if kind == "shop" else FRAME
    t, depth = 0.06, -REVEAL + 0.03
    f.box(s0, s1, y0, y0 + t, depth - 0.03, depth + 0.03, frame)
    f.box(s0, s1, y1 - t, y1, depth - 0.03, depth + 0.03, frame)
    f.box(s0, s0 + t, y0, y1, depth - 0.03, depth + 0.03, frame)
    f.box(s1 - t, s1, y0, y1, depth - 0.03, depth + 0.03, frame)
    mid = (s0 + s1) / 2
    f.box(mid - 0.025, mid + 0.025, y0, y1, depth - 0.025, depth + 0.025, frame)
    transom = y1 - (y1 - y0) * 0.28
    f.box(s0, s1, transom - 0.025, transom + 0.025, depth - 0.025, depth + 0.025, frame)


def window(f: Facade, s0, s1, y0, y1, *, rails: bool):
    opening(f, s0, s1, y0, y1, kind="window")
    f.box(s0 - 0.06, s1 + 0.06, y0 - 0.07, y0, -0.02, 0.07, STONE)  # sill
    if SHUTTER is not None:
        w = (s1 - s0) / 2
        f.box(s0 - w - 0.02, s0 - 0.02, y0, y1, 0.0, 0.035, SHUTTER)
        f.box(s1 + 0.02, s1 + w + 0.02, y0, y1, 0.0, 0.035, SHUTTER)
    if rails:  # wrought-iron "garde-corps" in front of the lower part
        top = y0 + 0.95
        f.box(s0 - 0.02, s1 + 0.02, top - 0.035, top, 0.06, 0.1, IRON)
        f.box(s0 - 0.02, s1 + 0.02, y0 + 0.05, y0 + 0.08, 0.06, 0.1, IRON)
        steps = max(2, int((s1 - s0) / 0.12))
        for i in range(steps + 1):
            s = s0 + (s1 - s0) * i / steps
            f.box(s - 0.008, s + 0.008, y0 + 0.05, top, 0.07, 0.09, IRON)


def facade(f: Facade, *, front: bool):
    spans = bays(f.length)
    door_bay = len(spans) // 2 if front else None
    shop = front and STYLE["ground_floor"] == "shop"
    for level in range(floors):
        base = level * floor_h
        holes: list[tuple[float, float, float, float, str]] = []
        for index, (b0, b1) in enumerate(spans):
            centre = (b0 + b1) / 2
            if level == 0 and index == door_bay:
                holes.append((centre - 0.62, centre + 0.62, 0.0, min(2.45, floor_h - 0.4), "door"))
            elif level == 0 and shop:
                top = min(2.9, floor_h - 0.35)
                holes.append((b0 + 0.2, b1 - 0.2, PLINTH_H, top, "shop"))
            else:
                ww = min(1.2, (b1 - b0) * 0.48)
                sill = 0.95 if level else 1.0
                wh = min(1.85, floor_h - sill - 0.3)
                holes.append((centre - ww / 2, centre + ww / 2, base + sill, base + sill + wh,
                              "window"))
        # Wall: vertical strips between openings, plus panels above/below each.
        top_of_band = base + floor_h
        edges = [0.0]
        for s0, s1, *_ in holes:
            edges += [s0, s1]
        edges.append(f.length)
        for k in range(0, len(edges), 2):
            if edges[k + 1] > edges[k] + 1e-6:
                f.quad(edges[k], edges[k + 1], base, top_of_band, 0.0, WALL)
        for s0, s1, y0, y1, kind in holes:
            y0_abs = y0 if kind in ("door", "shop") else y0
            y1_abs = y1
            if y0_abs > base + 1e-6:
                f.quad(s0, s1, base, y0_abs, 0.0, WALL)
            if y1_abs < top_of_band - 1e-6:
                f.quad(s0, s1, y1_abs, top_of_band, 0.0, WALL)
            if kind == "window":
                window(f, s0, s1, y0, y1, rails=STYLE.get("balconies", False) and front
                       and level == 1)
            else:
                opening(f, s0, s1, y0, y1, kind=kind)
                if kind == "door":
                    mid_s = (s0 + s1) / 2
                    p = f.point(mid_s, 0.0, 0.0)
                    door_info.update({"center": [round(v, 3) for v in p],
                                      "normal": list(f.n), "width_m": round(s1 - s0, 3)})
        # String course at the floor line above (not at the eaves: the cornice is there).
        if level < floors - 1:
            f.box(0.0, f.length, top_of_band - 0.08, top_of_band + 0.08, 0.0, 0.05, STONE)
    # Plinth, interrupted by the door.
    cuts = [(0.0, f.length)]
    if door_bay is not None and "center" in door_info:
        b0, b1 = spans[door_bay]
        centre = (b0 + b1) / 2
        cuts = [(0.0, centre - 0.62), (centre + 0.62, f.length)]
    for s0, s1 in cuts:
        f.box(s0, s1, 0.0, PLINTH_H, 0.0, 0.04, STONE)


hw, hd = W / 2, D / 2
FACADES = [
    (Facade("front", (hw, 0.0, hd), (0.0, 0.0, -1.0), (1.0, 0.0, 0.0), D), True),
    (Facade("back", (-hw, 0.0, -hd), (0.0, 0.0, 1.0), (-1.0, 0.0, 0.0), D), False),
    (Facade("north", (hw, 0.0, -hd), (-1.0, 0.0, 0.0), (0.0, 0.0, -1.0), W), False),
    (Facade("south", (-hw, 0.0, hd), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), W), False),
]
for index, (f, front) in enumerate(FACADES):
    _wf.progress(0.1 + 0.15 * index, f"façade {f.name}")
    facade(f, front=front)

# Cornice: front/back run full length past the corners, sides fit between.
c = 0.25
kit.box((hw + c / 2, H - 0.17, 0.0), (c, 0.34, D + 2 * c), STONE)
kit.box((-hw - c / 2, H - 0.17, 0.0), (c, 0.34, D + 2 * c), STONE)
kit.box((0.0, H - 0.17, -hd - c / 2), (W, 0.34, c), STONE)
kit.box((0.0, H - 0.17, hd + c / 2), (W, 0.34, c), STONE)

_wf.progress(0.75, "toiture")
ox, oz = 0.45, 0.3 if ROOF["type"] == "gable" else 0.45
R = float(ROOF["height_m"])
ex, ez = hw + ox, hd + oz
rise = R * ex / hw  # same slope over the overhang
y_eave = H + 0.0
A, B = (-ex, y_eave, -ez), (ex, y_eave, -ez)
C, Dd = (ex, y_eave, ez), (-ex, y_eave, ez)
if ROOF["type"] == "gable" or ez <= ex:
    r1, r2 = (0.0, y_eave + rise, -ez), (0.0, y_eave + rise, ez)
    if ROOF["type"] == "hip":  # short building: pyramid-like hip
        r1 = r2 = (0.0, y_eave + rise, 0.0)
else:
    r1, r2 = (0.0, y_eave + rise, -ez + ex), (0.0, y_eave + rise, ez - ex)
roof_kit = kit
# Winding is outward (counter-clockwise seen from outside); normals are not
# recomputed because facades are open surfaces, not a closed solid.
if r1 == r2:
    for a, b in ((B, C), (Dd, A), (A, B), (C, Dd)):
        roof_kit.polygon([b, a, r1], ROOF_MAT)
else:
    roof_kit.polygon([B, r1, r2, C], ROOF_MAT)
    roof_kit.polygon([A, Dd, r2, r1], ROOF_MAT)
    end_mat = WALL if ROOF["type"] == "gable" else ROOF_MAT
    roof_kit.polygon([B, A, r1], end_mat)
    roof_kit.polygon([Dd, C, r2], end_mat)
roof_kit.polygon([A, B, C, Dd], STONE)  # soffit under the overhang, facing down
# Ridge cap.
if r1 != r2:
    kit.box((0.0, y_eave + rise + 0.04, 0.0), (0.22, 0.12, abs(r2[2] - r1[2])), ROOF_MAT)
# Chimney on the back slope, rising past the ridge.
cx, cz = -hw * 0.45, hd * rng.uniform(-0.5, 0.5)
slope_y = y_eave + rise * (1 - abs(cx) / ex)
top = y_eave + rise + 0.7
kit.box((cx, (slope_y - 0.3 + top) / 2, cz), (0.6, top - slope_y + 0.3, 0.75), CHIMNEY)
kit.box((cx, top + 0.05, cz), (0.72, 0.1, 0.87), STONE)

_wf.progress(0.85, "export")
obj = kit.to_object("building", runtime=True, recalc=False)
objects = [obj]
glb = os.path.join(out, "building.glb")
_wf.export_glb(glb, objects)
has_preview = _wf.render_preview(os.path.join(out, "building.png"), objects)
_wf.save_source(os.path.join(out, "building.blend"))
_wf.progress(1.0, "terminé")

_wf.write_report(out, {
    "script": "building",
    "assets": {
        "building": {
            "files": {"runtime": "building.glb", "source": "building.blend",
                      **({"preview": "building.png"} if has_preview else {})},
            "bounds_m": _wf.runtime_bounds(objects),
            "triangles": _wf.triangles(objects),
            "materials": sorted({m.name for m in obj.data.materials}),
            "floors": floors,
            "collision": {"shape": "box", "center": [0.0, round(H / 2, 4), 0.0],
                          "size": [round(W, 4), round(H, 4), round(D, 4)]},
            "door": door_info,
            "footprint_m": [round(W, 4), round(D, 4)],
            "eaves_height_m": round(H, 4),
            "ridge_height_m": round(y_eave + rise, 4),
        },
    },
})
