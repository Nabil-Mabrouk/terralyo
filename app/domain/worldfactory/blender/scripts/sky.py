"""Physically based sky (Nishita) rendered to an equirectangular HDR.

No third-party HDRI: Cycles renders Blender's Nishita sky (atmospheric
scattering) through a panoramic camera. The final HDR has no sun disc — the
runtime adds the sun as a directional light with shadows — but a second
render WITH the disc measures the sun's real irradiance, so the sun/sky
ratio comes from the same atmosphere model, not a guess. Both are scaled so
that a white horizontal surface receives an irradiance of π (exposure 1).

Orientation is checked, not assumed: the brightest pixel of the sun-only
difference image is converted to a direction with three.js's equirect
mapping and compared with the requested sun direction.
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import _wf  # noqa: E402

params, out = _wf.parse_args()
_wf.reset_scene()
W = int(params["width"])
H = W // 2
AZ = math.radians(params["sun_azimuth_deg"])  # from north (-Z runtime), clockwise to east
EL = math.radians(params["sun_elevation_deg"])

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.use_denoising = False
scene.render.resolution_x = W
scene.render.resolution_y = H
scene.render.resolution_percentage = 100
scene.render.film_transparent = False
scene.view_settings.view_transform = "Standard"

cam_data = bpy.data.cameras.new("pano")
cam_data.type = "PANO"
cam_data.panorama_type = "EQUIRECTANGULAR"
camera = bpy.data.objects.new("pano", cam_data)
# Looking at Blender +X (= runtime +X, the image centre in three.js), up +Z.
camera.rotation_euler = (math.pi / 2, 0.0, -math.pi / 2)
scene.collection.objects.link(camera)
scene.camera = camera

world = bpy.data.worlds.new("sky")
world.use_nodes = True
scene.world = world
nodes, links = world.node_tree.nodes, world.node_tree.links
sky = nodes.new("ShaderNodeTexSky")
sky.sky_type = "NISHITA"
sky.sun_elevation = EL
# Blender's sun rotation runs from +Y (north) clockwise towards +X (east), like
# our azimuth (measured once with the check below; the check runs every time).
sky.sun_rotation = AZ % (2 * math.pi)
sky.altitude = 100.0
sky.air_density = float(params.get("air_density", 1.0))
sky.dust_density = float(params.get("dust_density", 1.0))
sky.ozone_density = float(params.get("ozone_density", 1.0))
links.new(sky.outputs["Color"], nodes["Background"].inputs["Color"])
nodes["Background"].inputs["Strength"].default_value = 1.0


def render(path: str, samples: int, disc: bool) -> np.ndarray:
    sky.sun_disc = disc
    scene.cycles.samples = samples
    scene.render.image_settings.file_format = "HDR"
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(path)
    pixels = np.array(image.pixels[:], dtype=np.float64).reshape(H, W, 4)[..., :3]
    bpy.data.images.remove(image)
    return pixels  # rows bottom-first: row 0 = lowest latitude


_wf.progress(0.1, "ciel sans disque solaire")
sky_rgb = render(os.path.join(out, "_sky-raw.hdr"), 16, disc=False)
_wf.progress(0.5, "mesure du soleil")
with_sun = render(os.path.join(out, "_sky-sun.hdr"), 64, disc=True)

lum = np.array([0.2126, 0.7152, 0.0722])
rows = (np.arange(H) + 0.5) / H          # three.js v (0 bottom, 1 top)
cols = (np.arange(W) + 0.5) / W          # three.js u
lat = (rows - 0.5) * math.pi
d_omega = (2 * math.pi / W) * (math.pi / H) * np.cos(lat)  # solid angle per pixel, per row

sky_l = sky_rgb @ lum
upper = lat > 0
e_sky = float(np.sum(sky_l[upper] * (np.sin(lat[upper]) * d_omega[upper])[:, None]))

sun_only = np.clip((with_sun - sky_rgb) @ lum, 0.0, None)
e_sun_perp = float(np.sum(sun_only * d_omega[:, None]))
peak_row, peak_col = np.unravel_index(np.argmax(sun_only), sun_only.shape)
p_lat = (rows[peak_row] - 0.5) * math.pi
p_lon = (cols[peak_col] - 0.5) * 2 * math.pi
found = np.array([math.cos(p_lat) * math.cos(p_lon), math.sin(p_lat),
                  math.cos(p_lat) * math.sin(p_lon)])  # three.js equirect inverse
wanted = np.array([math.sin(AZ) * math.cos(EL), math.sin(EL), -math.cos(AZ) * math.cos(EL)])
error_deg = math.degrees(math.acos(max(-1.0, min(1.0, float(found @ wanted)))))

e_total = e_sky + e_sun_perp * math.sin(EL)
scale = math.pi / e_total
final = bpy.data.images.new("sky", W, H, float_buffer=True, alpha=False)
rgba = np.concatenate([sky_rgb * scale, np.ones((H, W, 1))], axis=-1).astype(np.float32)
final.pixels.foreach_set(rgba.ravel())
final.file_format = "HDR"
final.save(filepath=os.path.join(out, "sky.hdr"))
for tmp in ("_sky-raw.hdr", "_sky-sun.hdr"):
    os.remove(os.path.join(out, tmp))

horizon = sky_rgb[np.argmin(np.abs(lat - math.radians(2.0)))].mean(axis=0) * scale
zenith = sky_rgb[-1].mean(axis=0) * scale
_wf.progress(1.0, "terminé")
_wf.write_report(out, {
    "script": "sky",
    "assets": {
        "sky": {
            "files": {"runtime": "sky.hdr"},
            "size_px": [W, H],
            "sun": {"azimuth_deg": params["sun_azimuth_deg"],
                    "elevation_deg": params["sun_elevation_deg"],
                    "direction": [round(float(v), 5) for v in wanted],
                    "intensity": round(e_sun_perp * scale, 4)},
            "environment_intensity": 1.0,
            "sun_to_sky_ratio": round(e_sun_perp / e_sky, 3),
            "orientation_error_deg": round(error_deg, 2),
            "measured_sun_direction": [round(float(v), 4) for v in found],
            "horizon_rgb": [round(float(v), 4) for v in horizon],
            "zenith_rgb": [round(float(v), 4) for v in zenith],
            "normalisation": "irradiance on a horizontal plane (sky + sun) = π",
            "collision": {"shape": "none"},
        },
    },
})
if error_deg > 3.0:
    _wf.say(f"WF_ERROR sky orientation off by {error_deg:.1f}°")
    sys.exit(4)
