"""Street furniture, one asset each (runtime coordinates, origin on the ground).

bench (cast-iron sides, wooden slats, seat facing +X), street-lamp (green
pole, glazed lantern that glows), terrace-set (bistro table and two chairs),
bollard, planter (with a shrub) and waste-bin. Each report carries its
collision box and its footprint for placement and QA.
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import _wf  # noqa: E402

params, out = _wf.parse_args()
_wf.reset_scene()
IRON, GREEN = _wf.lib("wf/metal-dark"), _wf.lib("wf/metal-green")
WOOD, STONE = _wf.lib("wf/wood-bench"), _wf.lib("wf/stone-limestone")
GLOW, LEAVES = _wf.lib("wf/lamp-glow"), _wf.lib("wf/leaves")


def bench(kit):
    for z in (-0.8, 0.8):  # cast-iron side frames
        kit.box((0.0, 0.22, z), (0.5, 0.06, 0.06), IRON)
        kit.box((0.18, 0.21, z), (0.06, 0.42, 0.06), IRON)
        kit.box((-0.18, 0.21, z), (0.06, 0.42, 0.06), IRON)
        kit.box((-0.25, 0.62, z), (0.06, 0.5, 0.06), IRON)
    for i in range(3):  # seat slats
        kit.box((0.18 - i * 0.16, 0.45, 0.0), (0.13, 0.04, 1.8), WOOD)
    for i in range(2):  # back slats
        kit.box((-0.26, 0.62 + i * 0.16, 0.0), (0.04, 0.12, 1.8), WOOD)
    return {"shape": "box", "center": [0.0, 0.43, 0.0], "size": [0.6, 0.86, 1.8]}


def street_lamp(kit):
    kit.cylinder((0, 0, 0), 0.45, 0.17, 0.14, 12, GREEN)
    kit.cylinder((0, 0.45, 0), 3.35, 0.07, 0.05, 10, GREEN)
    kit.box((0.0, 3.85, 0.0), (0.3, 0.05, 0.3), GREEN)
    kit.box((0.0, 4.1, 0.0), (0.26, 0.45, 0.26), GLOW)  # glazed lantern, emissive
    for dx in (-0.13, 0.13):
        for dz in (-0.13, 0.13):
            kit.box((dx, 4.1, dz), (0.03, 0.47, 0.03), GREEN)
    kit.cylinder((0, 4.33, 0), 0.22, 0.22, 0.02, 4, GREEN)  # pyramidal cap
    return {"shape": "box", "center": [0.0, 2.2, 0.0], "size": [0.34, 4.4, 0.34]}


def terrace_set(kit):
    kit.cylinder((0, 0, 0), 0.03, 0.22, 0.22, 16, IRON)
    kit.cylinder((0, 0.03, 0), 0.68, 0.03, 0.03, 8, IRON)
    kit.cylinder((0, 0.71, 0), 0.03, 0.36, 0.36, 24, STONE)  # marble-like top
    for side in (-1, 1):
        x = side * 0.62
        for dx in (-0.2, 0.2):
            for dz in (-0.2, 0.2):
                kit.box((x + dx, 0.22, dz), (0.03, 0.44, 0.03), IRON)
        kit.box((x, 0.46, 0.0), (0.44, 0.04, 0.44), WOOD)
        back = x + side * 0.21
        for dz in (-0.19, 0.19):  # back posts
            kit.box((back, 0.68, dz), (0.03, 0.45, 0.03), IRON)
        for y in (0.66, 0.86):  # back rails
            kit.box((back, y, 0.0), (0.03, 0.05, 0.4), IRON)
    return {"shape": "box", "center": [0.0, 0.45, 0.0], "size": [1.7, 0.9, 0.7]}


def bollard(kit):
    kit.cylinder((0, 0, 0), 0.8, 0.1, 0.085, 12, IRON)
    kit.sphere((0, 0.82, 0), 0.09, IRON, subdivisions=1)
    return {"shape": "box", "center": [0.0, 0.45, 0.0], "size": [0.22, 0.9, 0.22]}


def planter(kit):
    kit.box((0.0, 0.25, 0.0), (1.0, 0.5, 0.5), STONE)
    for i, (x, s) in enumerate(((-0.25, 0.32), (0.2, 0.36), (0.0, 0.28))):
        kit.sphere((x, 0.7, 0.02 * i), s, LEAVES, subdivisions=2, scale=(1.0, 0.85, 0.75))
    return {"shape": "box", "center": [0.0, 0.5, 0.0], "size": [1.0, 1.0, 0.55]}


def waste_bin(kit):
    kit.cylinder((0, 0, 0), 0.85, 0.22, 0.24, 16, GREEN)
    kit.cylinder((0, 0.85, 0), 0.05, 0.25, 0.25, 16, IRON)
    return {"shape": "box", "center": [0.0, 0.45, 0.0], "size": [0.5, 0.9, 0.5]}


BUILDERS = {"bench": bench, "street-lamp": street_lamp, "terrace-set": terrace_set,
            "bollard": bollard, "planter": planter, "waste-bin": waste_bin}

assets = {}
items = list(dict.fromkeys(params["items"]))
for index, name in enumerate(items):
    _wf.progress(index / len(items), name)
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    kit = _wf.MeshKit(runtime=True)
    collision = BUILDERS[name](kit)
    obj = kit.to_object(name, runtime=True, smooth=False)
    _wf.export_glb(os.path.join(out, f"{name}.glb"), [obj])
    files = {"runtime": f"{name}.glb"}
    if _wf.render_preview(os.path.join(out, f"{name}.png"), [obj], size=256):
        files["preview"] = f"{name}.png"
    bounds = _wf.runtime_bounds([obj])
    assets[name] = {"files": files, "bounds_m": bounds, "triangles": _wf.triangles([obj]),
                    "materials": sorted({m.name for m in obj.data.materials}),
                    "collision": collision,
                    "footprint_m": [round(bounds[1][0] - bounds[0][0], 3),
                                    round(bounds[1][2] - bounds[0][2], 3)]}
_wf.progress(1.0, "terminé")
_wf.write_report(out, {"script": "furniture", "assets": assets})
