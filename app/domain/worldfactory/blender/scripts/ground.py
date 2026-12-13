"""Ground and street (two assets), authored in runtime coordinates.

`ground`: grass terrain (wider than the playable world so the horizon is not
an edge) and paved plazas (cobbles, 2 cm proud of the grass: no z-fighting).
`street`: north–south carriageway (asphalt, top at 2 cm), dashed centre
line, edge lines, a zebra crossing at z = 0, granite curbs and paved
sidewalks raised to `sidewalk_height_m`, running up to the building line.
Both are walkable collision meshes.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _wf  # noqa: E402

params, out = _wf.parse_args()
_wf.reset_scene()
WORLD = float(params["world_size_m"])
T = WORLD * 2.2  # visual terrain extent
ROAD = float(params["road_width_m"])
WALK = float(params["sidewalk_width_m"])
WALK_H = float(params["sidewalk_height_m"])
CURB = 0.15
ROAD_TOP = 0.02

GRASS, COBBLE = _wf.lib("wf/grass"), _wf.lib("wf/cobble")
ASPHALT, PAVERS = _wf.lib("wf/asphalt"), _wf.lib("wf/pavers")
GRANITE, PAINT = _wf.lib("wf/granite"), _wf.lib("wf/paint-lane")

_wf.progress(0.1, "terrain")
ground = _wf.MeshKit(runtime=True)
ground.box((0.0, -0.25, 0.0), (T, 0.5, T), GRASS)
plazas = []
for plaza in params["plazas"]:
    (x0, z0), (x1, z1) = plaza["min"], plaza["max"]
    ground.box(((x0 + x1) / 2, -0.04, (z0 + z1) / 2), (x1 - x0, 0.12, z1 - z0), COBBLE)
    plazas.append({"min": [x0, ROAD_TOP, z0], "max": [x1, ROAD_TOP, z1]})
ground_obj = ground.to_object("ground", runtime=True)

_wf.progress(0.4, "rue")
street = _wf.MeshKit(runtime=True)
half = ROAD / 2
street.box((0.0, (ROAD_TOP - 0.1) / 2, 0.0), (ROAD, ROAD_TOP + 0.1, T), ASPHALT)
for side in (-1, 1):
    street.box((side * (half + CURB / 2), (WALK_H - 0.1) / 2, 0.0), (CURB, WALK_H + 0.1, T),
               GRANITE)
    street.box((side * (half + CURB + (WALK - CURB) / 2), (WALK_H - 0.1) / 2, 0.0),
               (WALK - CURB, WALK_H + 0.1, T), PAVERS)
    # continuous edge line, 25 cm from the curb
    street.box((side * (half - 0.3), ROAD_TOP + 0.002, 0.0), (0.1, 0.004, T), PAINT)
# dashed centre line: 3 m dash, 3.5 m gap, interrupted by the crossing
z = -T / 2
while z < T / 2:
    if abs(z + 1.5) > 3.5:
        street.box((0.0, ROAD_TOP + 0.002, z + 1.5), (0.12, 0.004, 3.0), PAINT)
    z += 6.5
# zebra crossing: 0.5 m bars parallel to the traffic, 0.5 m apart, 3 m long
bars = int((ROAD - 0.6) // 1.0)
start = -((bars - 1) * 1.0) / 2
for i in range(bars):
    street.box((start + i * 1.0, ROAD_TOP + 0.002, 0.0), (0.5, 0.004, 3.0), PAINT)
street_obj = street.to_object("street", runtime=True)

objects = {"ground": [ground_obj], "street": [street_obj]}
assets = {}
for name, objs in objects.items():
    _wf.progress(0.7, f"export {name}")
    _wf.export_glb(os.path.join(out, f"{name}.glb"), objs)
    assets[name] = {
        "files": {"runtime": f"{name}.glb"},
        "bounds_m": _wf.runtime_bounds(objs),
        "triangles": _wf.triangles(objs),
        "materials": sorted({m.name for o in objs for m in o.data.materials}),
        "collision": {"shape": "mesh"},
    }
has_preview = _wf.render_preview(os.path.join(out, "ground.png"),
                                 [ground_obj, street_obj], size=384)
if has_preview:
    assets["ground"]["files"]["preview"] = "ground.png"
_wf.save_source(os.path.join(out, "ground.blend"))
assets["ground"]["files"]["source"] = "ground.blend"
assets["ground"]["plazas"] = plazas
assets["street"]["support_surfaces"] = [
    {"min": [-half, 0.0, -T / 2], "max": [half, ROAD_TOP, T / 2], "top_m": ROAD_TOP},
    {"min": [half, 0.0, -T / 2], "max": [half + WALK, WALK_H, T / 2], "top_m": WALK_H},
    {"min": [-half - WALK, 0.0, -T / 2], "max": [-half, WALK_H, T / 2], "top_m": WALK_H},
]
assets["ground"]["support_surfaces"] = [
    {"min": p["min"][:1] + [0.0] + p["min"][2:], "max": p["max"], "top_m": ROAD_TOP}
    for p in plazas
]
_wf.progress(1.0, "terminé")
_wf.write_report(out, {"script": "ground", "assets": assets})
