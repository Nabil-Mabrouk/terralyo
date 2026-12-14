"""Stylised facade kit for real places (built once, at development time).

Run with the pinned Blender (4.5.17 LTS):

    blender -b --factory-startup --disable-autoexec -noaudio --python-exit-code 3 \
        --python tools/blender/stylized_kit.py -- --out app/domain/worldfactory/geo/kit

Writes `stylized-kit.glb` (one mesh per piece) and `stylized-kit.json` (piece
list, triangle counts, Blender version) next to it, plus a preview render.
The kit is committed with the code: the server assembles facades from it, so
building a real place never needs Blender.

Piece frame (runtime, metres): x along the wall, y up, z out of the wall.
Origin: bottom centre of the opening, on the wall plane (z = 0). Walls are
not cut: every visible part sits in front of the wall (z > 0), the frame's
depth gives the recess. Materials `kit/<name>`: the server recolours them
(shutters, awnings, frames) per building and region.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                                "app", "domain", "worldfactory", "blender", "scripts"))

import bpy  # noqa: E402

import _wf  # noqa: E402

KIT_VERSION = "1.0.0"

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(args[args.index("--out") + 1]) if "--out" in args else os.getcwd()
os.makedirs(OUT, exist_ok=True)
_wf.reset_scene()

M = {name: _wf.factor_material(f"kit/{name}", colour, roughness)
     for name, colour, roughness in (
         ("frame", (0.86, 0.84, 0.80), 0.6),
         ("glass", (0.10, 0.17, 0.26), 0.15),
         ("sill", (0.72, 0.68, 0.60), 0.8),
         ("shutter", (0.20, 0.36, 0.42), 0.6),
         ("wood", (0.36, 0.20, 0.11), 0.6),
         ("iron", (0.10, 0.11, 0.12), 0.5),
         ("awning-a", (0.70, 0.18, 0.16), 0.8),
         ("awning-b", (0.92, 0.89, 0.82), 0.8),
         ("cornice", (0.90, 0.87, 0.80), 0.8),
         ("step", (0.62, 0.60, 0.56), 0.85),
     )}

WIN_W, WIN_H = 1.1, 1.5


def frame(kit, w, h, depth=0.10, border=0.09):
    """Frame around an opening of w × h (bottom centre at the origin)."""
    kit.box((0, h + border / 2, depth / 2), (w + 2 * border, border, depth), M["frame"])
    kit.box((-(w + border) / 2, h / 2, depth / 2), (border, h, depth), M["frame"])
    kit.box(((w + border) / 2, h / 2, depth / 2), (border, h, depth), M["frame"])


def window(name, *, shutters=False, rail=False):
    kit = _wf.MeshKit(runtime=True)
    frame(kit, WIN_W, WIN_H)
    kit.box((0, WIN_H / 2, 0.02), (WIN_W, WIN_H, 0.04), M["glass"])
    kit.box((0, WIN_H * 0.62, 0.05), (WIN_W, 0.05, 0.03), M["frame"])  # transom
    kit.box((0, WIN_H / 2, 0.05), (0.05, WIN_H, 0.03), M["frame"])  # mullion
    kit.box((0, -0.05, 0.09), (WIN_W + 0.3, 0.10, 0.18), M["sill"])
    if shutters:
        for side in (-1, 1):
            x = side * (WIN_W / 2 + 0.09 + 0.29)
            kit.box((x, WIN_H / 2, 0.04), (0.56, WIN_H, 0.05), M["shutter"])
            for y in (0.32, WIN_H - 0.32):  # two raised bands, the stylised slats
                kit.box((x, y, 0.075), (0.48, 0.10, 0.02), M["shutter"])
    if rail:
        kit.box((0, 0.95, 0.20), (WIN_W + 0.3, 0.06, 0.06), M["iron"])
        kit.box((0, 0.10, 0.20), (WIN_W + 0.3, 0.05, 0.05), M["iron"])
        for i in range(5):
            x = -WIN_W / 2 - 0.1 + i * (WIN_W + 0.2) / 4
            kit.box((x, 0.52, 0.20), (0.035, 0.85, 0.035), M["iron"])
    return kit.to_object(name, uv=False)


def door():
    kit = _wf.MeshKit(runtime=True)
    w, h = 1.2, 2.5
    frame(kit, w, h, depth=0.14, border=0.12)
    kit.box((0, h * 0.4, 0.03), (w, h * 0.8, 0.06), M["wood"])
    kit.box((0, h * 0.9, 0.02), (w, h * 0.2, 0.04), M["glass"])
    for y in (0.45, 1.25):  # panels
        kit.box((0, y, 0.07), (w * 0.75, 0.5, 0.02), M["wood"])
    kit.box((0, -0.06, 0.25), (w + 0.5, 0.12, 0.5), M["step"])
    return kit.to_object("door", uv=False)


def shop():
    """A 3 m shopfront module: wide glass, frame, striped awning."""
    kit = _wf.MeshKit(runtime=True)
    w, h = 2.6, 2.6
    frame(kit, w, h, depth=0.12, border=0.12)
    kit.box((0, h / 2 + 0.2, 0.02), (w, h - 0.4, 0.04), M["glass"])
    kit.box((0, 0.1, 0.05), (w, 0.2, 0.1), M["frame"])  # stall riser
    kit.box((0, h + 0.35, 0.05), (w + 0.4, 0.4, 0.10), M["frame"])  # sign band
    stripes = 6
    for i in range(stripes):  # sloping awning, alternating stripes
        x = -w / 2 + (i + 0.5) * w / stripes
        mat = M["awning-a"] if i % 2 == 0 else M["awning-b"]
        kit.box((x, h + 0.02, 0.55),
                (w / stripes, 0.05, 1.05), mat,
                matrix=_tilt(0.42))
        kit.box((x, h - 0.38, 1.06), (w / stripes, 0.30, 0.04), mat)  # valance
    return kit.to_object("shop", uv=False)


def _tilt(angle):
    from mathutils import Matrix
    return Matrix.Rotation(angle, 4, "X")


def cornice():
    """1 m long cornice, origin at its middle on the wall top; scaled along x by the server."""
    kit = _wf.MeshKit(runtime=True)
    kit.box((0, -0.18, 0.08), (1.0, 0.16, 0.16), M["cornice"])
    kit.box((0, -0.04, 0.16), (1.0, 0.12, 0.32), M["cornice"])
    kit.box((0, -0.34, 0.04), (1.0, 0.10, 0.08), M["cornice"])
    return kit.to_object("cornice", uv=False)


def string_course():
    """1 m long band between ground floor and first floor; scaled along x."""
    kit = _wf.MeshKit(runtime=True)
    kit.box((0, 0.0, 0.05), (1.0, 0.18, 0.10), M["cornice"])
    return kit.to_object("string-course", uv=False)


pieces = [
    window("window"),
    window("window-shutters", shutters=True),
    window("window-rail", rail=True),
    door(),
    shop(),
    cornice(),
    string_course(),
]
_wf.apply_transforms(pieces)
path = os.path.join(OUT, "stylized-kit.glb")
_wf.export_glb(path, pieces)
report = {
    "kit_version": KIT_VERSION,
    "blender": bpy.app.version_string,
    "pieces": {o.name: {"triangles": _wf.triangles([o]),
                        "bounds": _wf.runtime_bounds([o])} for o in pieces},
}
with open(os.path.join(OUT, "stylized-kit.json"), "w", encoding="utf-8") as fh:
    json.dump(report, fh, indent=2, sort_keys=True)
for i, obj in enumerate(pieces):  # side by side for the preview only (already exported)
    obj.location.x = i * 3.6
bpy.context.view_layer.update()
_wf.render_preview(os.path.join(OUT, "..", "..", "..", "..", "..", "docs", "world-factory",
                                "development", "evidence", "M6", "stylized-kit.png"),
                   pieces, size=512)
print("KIT", json.dumps(report["pieces"]))
