"""Shared PBR material library: one GLB, every `wf/<name>` material.

Textures (base colour sRGB, normal and ORM = occlusion/roughness/metallic,
linear) are synthesised by `textures.py`, tileable, then wired into
Principled BSDF materials with a Mapping node (1 / tile size): the glTF
exporter writes KHR_texture_transform, and because every generated mesh has
metric UVs, any mesh can wear any material at its real scale. Variants of a
family (plaster colours, shutter paints) share the normal and ORM images.
The runtime loads this GLB once and swaps materials by name.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import _wf  # noqa: E402
import textures as tx  # noqa: E402

params, out = _wf.parse_args()
_wf.reset_scene()
N = int(params["size"])
SEED = int(params["seed"])
ONLY = set(params.get("only") or [])
TMP = os.path.join(out, "_textures")
os.makedirs(TMP, exist_ok=True)

# name -> (family key, tile size in metres, builder(n, rng) -> texture dict)
TEXTURED = {
    "plaster-cream": ("plaster", 2.5, lambda n, r: tx.plaster(n, r, (0.66, 0.6, 0.48))),
    "plaster-ochre": ("plaster", 2.5, lambda n, r: tx.plaster(n, r, (0.62, 0.4, 0.18))),
    "plaster-rose": ("plaster", 2.5, lambda n, r: tx.plaster(n, r, (0.6, 0.38, 0.32))),
    "plaster-grey": ("plaster", 2.5, lambda n, r: tx.plaster(n, r, (0.5, 0.5, 0.48))),
    "stone-limestone": ("ashlar", 1.2, lambda n, r: tx.masonry(
        n, r, cols=2, rows=4, bond=0.5, mortar_m=0.008, tile_m=1.2, stone=(0.62, 0.56, 0.44),
        mortar=(0.5, 0.47, 0.4), var=0.05, chamfer_m=0.01, rough=0.78)),
    "brick-red": ("brick", 1.0, lambda n, r: tx.masonry(
        n, r, cols=4, rows=14, bond=0.5, mortar_m=0.01, tile_m=1.0, stone=(0.36, 0.12, 0.07),
        mortar=(0.5, 0.48, 0.44), var=0.12, chamfer_m=0.004, rough=0.82)),
    "cobble": ("cobble", 1.0, lambda n, r: tx.masonry(
        n, r, cols=8, rows=10, bond=0.5, mortar_m=0.014, tile_m=1.0, stone=(0.3, 0.28, 0.26),
        mortar=(0.2, 0.18, 0.14), var=0.14, chamfer_m=0.02, dome=0.6, rough=0.7)),
    "pavers": ("pavers", 1.2, lambda n, r: tx.masonry(
        n, r, cols=3, rows=3, bond=0.0, mortar_m=0.006, tile_m=1.2, stone=(0.42, 0.41, 0.39),
        mortar=(0.2, 0.2, 0.19), var=0.04, chamfer_m=0.003, rough=0.85)),
    "roof-tiles": ("tiles", 1.0, lambda n, r: tx.shingles(
        n, r, cols=5, rows=4, color=(0.42, 0.15, 0.07), var=0.1, rough=0.7)),
    "slate": ("slate", 1.0, lambda n, r: tx.shingles(
        n, r, cols=4, rows=6, color=(0.11, 0.12, 0.14), var=0.12, rough=0.55, curve=0.1)),
    "shutter-green": ("shutter", 1.0, lambda n, r: tx.planks(
        n, r, cols=8, color=(0.06, 0.16, 0.09), var=0.03, grain_amount=0.05, rough=0.55)),
    "shutter-blue": ("shutter", 1.0, lambda n, r: tx.planks(
        n, r, cols=8, color=(0.07, 0.14, 0.27), var=0.03, grain_amount=0.05, rough=0.55)),
    "shutter-grey": ("shutter", 1.0, lambda n, r: tx.planks(
        n, r, cols=8, color=(0.3, 0.31, 0.31), var=0.03, grain_amount=0.05, rough=0.55)),
    "wood-door": ("door", 1.0, lambda n, r: tx.planks(
        n, r, cols=6, color=(0.17, 0.08, 0.035), var=0.08, grain_amount=0.25, rough=0.45)),
    "wood-bench": ("bench", 1.0, lambda n, r: tx.planks(
        n, r, cols=10, color=(0.33, 0.2, 0.1), var=0.1, grain_amount=0.3, rough=0.6,
        groove=0.02)),
    "asphalt": ("asphalt", 4.0, tx.asphalt),
    "grass": ("grass", 3.0, tx.grass),
    "granite": ("granite", 1.0, tx.granite),
    "bark-plane": ("bark", 1.0, tx.bark_plane),
    "leaves": ("leaves", 1.0, lambda n, r: tx.leaves(n, r, (0.07, 0.17, 0.04))),
    "leaves-dark": ("leaves", 1.0, lambda n, r: tx.leaves(n, r, (0.045, 0.11, 0.035))),
}
FACTORS = {  # untextured materials: (base colour linear, roughness, metallic, emission)
    "metal-dark": ((0.035, 0.035, 0.04), 0.45, 1.0, None),
    "metal-green": ((0.03, 0.09, 0.06), 0.4, 0.6, None),
    "paint-white": ((0.8, 0.8, 0.77), 0.45, 0.0, None),
    "paint-lane": ((0.78, 0.78, 0.75), 0.6, 0.0, None),
    "glass": ((0.015, 0.02, 0.025), 0.06, 0.0, None),
    "lamp-glow": ((1.0, 0.85, 0.6), 0.3, 0.0, (1.0, 0.8, 0.5)),
}
SMALL = {"leaves", "bark"}  # families at half resolution (seen small on screen)
QUALITY = 85  # JPEG quality of every library image

if ONLY:
    TEXTURED = {k: v for k, v in TEXTURED.items() if k in ONLY}
    FACTORS = {k: v for k, v in FACTORS.items() if k in ONLY}


def image(name: str, rgb: np.ndarray, colorspace: str, quality: int) -> bpy.types.Image:
    n = rgb.shape[0]
    img = bpy.data.images.new(name, n, n, alpha=False)
    img.colorspace_settings.name = colorspace
    rgba = np.concatenate([rgb, np.ones((n, n, 1))], axis=-1).astype(np.float32)
    img.pixels.foreach_set(rgba.ravel())
    path = os.path.join(TMP, f"{name}.jpg")
    img.file_format = "JPEG"
    img.save(filepath=path, quality=quality)
    loaded = bpy.data.images.load(path)
    loaded.name = name
    loaded.colorspace_settings.name = colorspace
    bpy.data.images.remove(img)
    return loaded


def occlusion_group() -> bpy.types.NodeTree:
    group = bpy.data.node_groups.get("glTF Material Output")
    if group is None:
        group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
        group.interface.new_socket("Thickness", in_out="INPUT", socket_type="NodeSocketFloat")
        group.nodes.new("NodeGroupInput")
    return group


def textured_material(name: str, tile_m: float, base: bpy.types.Image, orm: bpy.types.Image,
                      normal: bpy.types.Image) -> bpy.types.Material:
    material = bpy.data.materials.new(f"wf/{name}")
    material.use_nodes = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    bsdf = nodes["Principled BSDF"]
    coords = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.vector_type = "POINT"
    mapping.inputs["Scale"].default_value = (1 / tile_m, 1 / tile_m, 1.0)
    links.new(coords.outputs["UV"], mapping.inputs["Vector"])

    def tex(img):
        node = nodes.new("ShaderNodeTexImage")
        node.image = img
        node.interpolation = "Linear"
        links.new(mapping.outputs["Vector"], node.inputs["Vector"])
        return node

    links.new(tex(base).outputs["Color"], bsdf.inputs["Base Color"])
    split = nodes.new("ShaderNodeSeparateColor")
    links.new(tex(orm).outputs["Color"], split.inputs["Color"])
    links.new(split.outputs["Green"], bsdf.inputs["Roughness"])
    links.new(split.outputs["Blue"], bsdf.inputs["Metallic"])
    output = nodes.new("ShaderNodeGroup")
    output.node_tree = occlusion_group()
    links.new(split.outputs["Red"], output.inputs["Occlusion"])
    normal_node = nodes.new("ShaderNodeNormalMap")
    links.new(tex(normal).outputs["Color"], normal_node.inputs["Color"])
    links.new(normal_node.outputs["Normal"], bsdf.inputs["Normal"])
    material["wf_tile_m"] = tile_m
    material.use_backface_culling = True
    return material


materials: list[bpy.types.Material] = []
report_materials: dict[str, dict] = {}
shared: dict[str, tuple] = {}
total = len(TEXTURED) + 1
for index, (name, (family, tile_m, build)) in enumerate(sorted(TEXTURED.items())):
    _wf.progress(index / total, f"texture {name}")
    n = N // 2 if family in SMALL else N
    data = build(n, tx.rng_for(SEED, family))
    if family not in shared:
        # Normal and ORM carry lower frequencies than the albedo: half resolution
        # (2×2 box filter of the full-resolution maps, still periodic).
        normal_rgb = tx.downsample(tx.normal_map(data["height"], data["normal_strength"]))
        ao = tx.cavity(data["height"], data["ao_amount"]) if data["ao_amount"] else \
            np.ones_like(data["height"])
        metal = np.full_like(data["height"], data["metal"])
        orm_rgb = tx.downsample(np.stack([ao, data["rough"], metal], axis=-1))
        shared[family] = (image(f"{family}-normal", normal_rgb, "Non-Color", QUALITY),
                          image(f"{family}-orm", orm_rgb, "Non-Color", QUALITY))
    normal_img, orm_img = shared[family]
    base_img = image(f"{name}-base", tx.srgb(data["albedo"]), "sRGB", QUALITY)
    material = textured_material(name, tile_m, base_img, orm_img, normal_img)
    mean = data["albedo"].reshape(-1, 3).mean(axis=0)
    material.diffuse_color = (*[float(c) for c in mean], 1.0)
    materials.append(material)
    report_materials[f"wf/{name}"] = {"tile_m": tile_m, "texture_px": n, "family": family,
                                      "mean_albedo_linear": [round(float(c), 4) for c in mean],
                                      "mean_roughness": round(float(data["rough"].mean()), 3)}

for name, (colour, rough, metal, emission) in sorted(FACTORS.items()):
    material = _wf.factor_material(f"wf/{name}", colour, roughness=rough, metallic=metal,
                                   emission=emission, emission_strength=4.0 if emission else 0.0)
    materials.append(material)
    report_materials[f"wf/{name}"] = {"tile_m": None, "texture_px": 0, "family": None,
                                      "mean_albedo_linear": list(colour),
                                      "mean_roughness": rough}

_wf.progress(0.9, "assemblage de la bibliothèque")
objects = []
for index, material in enumerate(materials):
    kit = _wf.MeshKit()
    x, y = (index % 6) * 1.2, (index // 6) * 1.2
    kit.quad([(x, y, 0), (x + 1, y, 0), (x + 1, y + 1, 0), (x, y + 1, 0)], material)
    obj = kit.to_object(f"swatch-{material.name.replace('/', '-')}")
    objects.append(obj)

glb = os.path.join(out, "material-library.glb")
_wf.export_glb(glb, objects)

# Preview: spheres wearing each material (not exported).
preview_objects = []
for index, material in enumerate(materials):
    kit = _wf.MeshKit()
    kit.uv_sphere(((index % 6) * 1.0, -(index // 6) * 1.0, 0.45), 0.45, material)
    preview_objects.append(kit.to_object(f"preview-{index}", smooth=True))
for obj in objects:
    obj.hide_render = True
has_preview = _wf.render_preview(os.path.join(out, "material-library.png"), preview_objects,
                                 size=512)
_wf.save_source(os.path.join(out, "material-library.blend"))
_wf.progress(1.0, "terminé")

_wf.write_report(out, {
    "script": "materials",
    "assets": {
        "material-library": {
            "files": {"runtime": "material-library.glb", "source": "material-library.blend",
                      **({"preview": "material-library.png"} if has_preview else {})},
            "materials": report_materials,
            "texture_size_px": N,
            "collision": {"shape": "none"},
        },
    },
})
