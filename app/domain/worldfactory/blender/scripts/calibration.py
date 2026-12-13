"""Calibration scene (docs/world-factory/docs/03-visual-experience.md).

1 m reference cube, roughness/metal sphere rows, an 18 % grey card and a
1 m grid on a 6×4 m plate. Used to check scale (the cube must measure exactly
1 m once in the runtime) and how the browser renders materials and exposure.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _wf  # noqa: E402

params, out = _wf.parse_args()
_wf.reset_scene()
_wf.progress(0.05, "scène de calibration")

GREY18 = (0.18, 0.18, 0.18)  # linear albedo of an 18 % grey card
plate = _wf.factor_material("calib/plate", (0.32, 0.32, 0.32), roughness=0.9)
line = _wf.factor_material("calib/grid", (0.03, 0.03, 0.03), roughness=0.9)
card = _wf.factor_material("calib/grey-18", GREY18, roughness=0.95)
cube_mat = _wf.factor_material("calib/cube", (0.8, 0.8, 0.8), roughness=0.6)

kit = _wf.MeshKit()
kit.box((0.0, 0.0, -0.01), (6.0, 4.0, 0.02), plate)
for i in range(7):  # 1 m grid lines (2 cm wide, 2 mm proud of the plate)
    kit.box((-3.0 + i, 0.0, 0.001), (0.02, 4.0, 0.002), line)
for j in range(5):
    kit.box((0.0, -2.0 + j, 0.001), (6.0, 0.02, 0.002), line)
kit.box((-2.0, 1.2, 0.35), (0.5, 0.02, 0.7), card)  # vertical grey card facing south
base = kit.to_object("calibration-plate")

cube_kit = _wf.MeshKit()
cube_kit.box((-1.5, -1.0, 0.5), (1.0, 1.0, 1.0), cube_mat)
cube = cube_kit.to_object("calibration-cube-1m")

spheres = []
rough_values = params.get("roughness", [0.0, 0.25, 0.5, 0.75, 1.0])
for row, metallic in enumerate((0.0, 1.0)):
    for col, rough in enumerate(rough_values):
        name = f"calib/sphere-m{int(metallic)}-r{int(rough * 100):03d}"
        colour = (0.5, 0.5, 0.5) if metallic == 0 else (0.91, 0.92, 0.92)
        material = _wf.factor_material(name, colour, roughness=rough, metallic=metallic)
        kit_s = _wf.MeshKit()
        kit_s.uv_sphere((0.2 + col * 0.6, -0.3 + row * 0.8, 0.25), 0.25, material)
        spheres.append(kit_s.to_object(f"sphere-m{int(metallic)}-r{int(rough * 100):03d}",
                                       smooth=True))
_wf.progress(0.5, "export GLB")

objects = [base, cube, *spheres]
_wf.apply_transforms(objects)
cube_bounds = _wf.runtime_bounds([cube])
size = [round(hi - lo, 6) for lo, hi in zip(*cube_bounds)]
glb = os.path.join(out, "calibration.glb")
_wf.export_glb(glb, objects)
preview = os.path.join(out, "calibration.png")
has_preview = _wf.render_preview(preview, objects)
source = os.path.join(out, "calibration.blend")
_wf.save_source(source)
_wf.progress(1.0, "terminé")

_wf.write_report(out, {
    "script": "calibration",
    "assets": {
        "calibration": {
            "files": {"runtime": "calibration.glb", "source": "calibration.blend",
                      **({"preview": "calibration.png"} if has_preview else {})},
            "bounds_m": _wf.runtime_bounds(objects),
            "triangles": _wf.triangles(objects),
            "cube_size_m": size,
            "materials": sorted(m.name for m in _wf._MATERIALS.values()),
            "collision": {"shape": "none"},
        },
    },
})
