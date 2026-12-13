"""Shared helpers for the approved World Factory Blender scripts.

Runs INSIDE Blender (bpy, bmesh, mathutils, numpy are Blender's own). Every
approved script is invoked as:

    blender -b --factory-startup --disable-autoexec -noaudio \
        --python-exit-code 3 --python <script> -- --params <json> --out <dir>

Conventions (docs/world-factory/contracts/production.md):
- metres; Blender Z-up is converted to glTF Y-up by the exporter
  (Blender +Y = runtime -Z = north, Blender +X = runtime +X = east);
- every object has its transform applied before export, so glTF nodes carry
  identity transforms and accessor min/max are real metric bounds;
- UVs are metric (1 UV unit = 1 m): the shared material library scales its
  textures with KHR_texture_transform, so any mesh can use any material;
- material names are `wf/<name>`: the runtime swaps them for the textured
  library material of the same name (the factors here are the fallback look);
- progress goes to stdout as `WF_PROGRESS <fraction> <message>`, the result
  is `report.json` in the output directory. Nothing is read from the network.
"""

import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

UP = Vector((0.0, 0.0, 1.0))
# Runtime (x, y, z) -> Blender (x, -z, y): +90° about X. The glTF exporter
# applies the inverse, so geometry authored in runtime coordinates comes back
# exactly as authored.
RUNTIME_TO_BLENDER = Matrix.Rotation(math.radians(90.0), 4, "X")

# Fallback look of every library material (mean albedo of its texture, linear).
LIBRARY = {
    "wf/plaster-cream": ((0.66, 0.6, 0.48), 0.86, 0.0),
    "wf/plaster-ochre": ((0.62, 0.4, 0.18), 0.86, 0.0),
    "wf/plaster-rose": ((0.6, 0.38, 0.32), 0.86, 0.0),
    "wf/plaster-grey": ((0.5, 0.5, 0.48), 0.86, 0.0),
    "wf/stone-limestone": ((0.6, 0.55, 0.43), 0.8, 0.0),
    "wf/brick-red": ((0.36, 0.13, 0.08), 0.84, 0.0),
    "wf/cobble": ((0.27, 0.25, 0.23), 0.75, 0.0),
    "wf/pavers": ((0.4, 0.39, 0.37), 0.86, 0.0),
    "wf/roof-tiles": ((0.36, 0.13, 0.06), 0.7, 0.0),
    "wf/slate": ((0.1, 0.11, 0.13), 0.55, 0.0),
    "wf/shutter-green": ((0.06, 0.16, 0.09), 0.55, 0.0),
    "wf/shutter-blue": ((0.07, 0.14, 0.27), 0.55, 0.0),
    "wf/shutter-grey": ((0.3, 0.31, 0.31), 0.55, 0.0),
    "wf/wood-door": ((0.16, 0.08, 0.035), 0.45, 0.0),
    "wf/wood-bench": ((0.32, 0.19, 0.1), 0.6, 0.0),
    "wf/asphalt": ((0.08, 0.08, 0.085), 0.9, 0.0),
    "wf/grass": ((0.13, 0.21, 0.07), 0.95, 0.0),
    "wf/granite": ((0.36, 0.36, 0.37), 0.62, 0.0),
    "wf/bark-plane": ((0.4, 0.38, 0.3), 0.8, 0.0),
    "wf/leaves": ((0.07, 0.16, 0.04), 0.72, 0.0),
    "wf/leaves-dark": ((0.045, 0.1, 0.035), 0.72, 0.0),
    "wf/metal-dark": ((0.035, 0.035, 0.04), 0.45, 1.0),
    "wf/metal-green": ((0.03, 0.09, 0.06), 0.4, 0.6),
    "wf/paint-white": ((0.8, 0.8, 0.77), 0.45, 0.0),
    "wf/paint-lane": ((0.78, 0.78, 0.75), 0.6, 0.0),
    "wf/glass": ((0.015, 0.02, 0.025), 0.06, 0.0),
}


def lib(name: str) -> "bpy.types.Material":
    """A library material by name (`wf/...`) with its fallback factors."""
    if name == "wf/lamp-glow":
        return factor_material(name, (1.0, 0.85, 0.6), roughness=0.3,
                               emission=(1.0, 0.8, 0.5), emission_strength=4.0)
    colour, rough, metal = LIBRARY[name]
    return factor_material(name, colour, roughness=rough, metallic=metal)



def parse_args() -> tuple[dict, str]:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    params_path = argv[argv.index("--params") + 1]
    out_dir = argv[argv.index("--out") + 1]
    with open(params_path, encoding="utf-8") as handle:
        params = json.load(handle)
    os.makedirs(out_dir, exist_ok=True)
    return params, out_dir


def say(line: str) -> None:
    """One UTF-8 line on stdout (Blender's console stream is not UTF-8 on Windows)."""
    sys.stdout.flush()
    os.write(1, (line + "\n").encode("utf-8"))


def progress(fraction: float, message: str) -> None:
    say(f"WF_PROGRESS {max(0.0, min(1.0, fraction)):.3f} {message}")


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0


def write_report(out_dir: str, report: dict) -> None:
    report = {**report, "blender": bpy.app.version_string}
    with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=1, sort_keys=True)


# ------------------------------------------------------------------ materials

_MATERIALS: dict[str, bpy.types.Material] = {}


def factor_material(name: str, color, roughness: float = 0.8, metallic: float = 0.0,
                    emission=None, emission_strength: float = 0.0) -> bpy.types.Material:
    """Untextured Principled material named `name` (fallback look)."""
    if name in _MATERIALS:
        return _MATERIALS[name]
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    rgba = (*color[:3], 1.0)
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*emission[:3], 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    material.diffuse_color = rgba
    material.use_backface_culling = True
    _MATERIALS[name] = material
    return material


# ----------------------------------------------------------------- mesh kit

class MeshKit:
    """Accumulates geometry in one bmesh with per-face material slots."""

    def __init__(self, runtime: bool = False) -> None:
        """`runtime=True`: coordinates are runtime ones (Y up); cylinders stand on Y."""
        self.bm = bmesh.new()
        self.slots: list[bpy.types.Material] = []
        self.runtime = runtime

    def slot(self, material: bpy.types.Material) -> int:
        if material not in self.slots:
            self.slots.append(material)
        return self.slots.index(material)

    def _tag(self, faces, material) -> list:
        index = self.slot(material)
        for face in faces:
            face.material_index = index
        return list(faces)

    def box(self, center, size, material, rotation_z: float = 0.0, matrix=None) -> list:
        """Box: centre and full size in metres, optional Z rotation or extra
        matrix applied about the centre (e.g. a roof slope)."""
        result = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = result["verts"]
        local = Matrix.Rotation(rotation_z, 4, "Z") if matrix is None else Matrix(matrix)
        matrix = (Matrix.Translation(Vector(center)) @ local @ Matrix.Diagonal((*size, 1.0)))
        bmesh.ops.transform(self.bm, matrix=matrix, verts=verts)
        faces = {f for v in verts for f in v.link_faces}
        return self._tag(faces, material)

    def quad(self, corners, material) -> list:
        verts = [self.bm.verts.new(Vector(c)) for c in corners]
        return self._tag([self.bm.faces.new(verts)], material)

    def polygon(self, points, material) -> list:
        verts = [self.bm.verts.new(Vector(p)) for p in points]
        return self._tag([self.bm.faces.new(verts)], material)

    def cylinder(self, base, height, radius_bottom, radius_top, segments, material,
                 cap_ends: bool = True) -> list:
        result = bmesh.ops.create_cone(
            self.bm, cap_ends=cap_ends, cap_tris=False, segments=segments,
            radius1=radius_bottom, radius2=radius_top, depth=height)
        verts = result["verts"]
        if self.runtime:  # Z axis -> Y axis
            bmesh.ops.transform(self.bm, matrix=Matrix.Rotation(-math.pi / 2, 4, "X"),
                                verts=verts)
            offset = Vector((0, height / 2, 0))
        else:
            offset = Vector((0, 0, height / 2))
        bmesh.ops.translate(self.bm, vec=Vector(base) + offset, verts=verts)
        faces = {f for v in verts for f in v.link_faces}
        return self._tag(faces, material)

    def sphere(self, center, radius, material, subdivisions: int = 2,
               scale=(1.0, 1.0, 1.0)) -> list:
        result = bmesh.ops.create_icosphere(self.bm, subdivisions=subdivisions, radius=radius)
        verts = result["verts"]
        matrix = Matrix.Translation(Vector(center)) @ Matrix.Diagonal((*scale, 1.0))
        bmesh.ops.transform(self.bm, matrix=matrix, verts=verts)
        faces = {f for v in verts for f in v.link_faces}
        return self._tag(faces, material)

    def uv_sphere(self, center, radius, material, segments: int = 32, rings: int = 16) -> list:
        result = bmesh.ops.create_uvsphere(self.bm, u_segments=segments, v_segments=rings,
                                           radius=radius)
        verts = result["verts"]
        bmesh.ops.translate(self.bm, vec=Vector(center), verts=verts)
        faces = {f for v in verts for f in v.link_faces}
        return self._tag(faces, material)

    def to_object(self, name: str, *, smooth: bool = False, uv: bool = True,
                  merge: bool = True, runtime: bool | None = None,
                  recalc: bool = True) -> bpy.types.Object:
        """`runtime=True`: the geometry was authored in runtime coordinates
        (Y up, -Z north) and is rotated into Blender's Z-up frame first."""
        if self.runtime if runtime is None else runtime:
            bmesh.ops.transform(self.bm, matrix=RUNTIME_TO_BLENDER, verts=self.bm.verts)
        if merge:
            bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=1e-5)
        if recalc:
            bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        if uv:
            metric_uv(self.bm)
        mesh = bpy.data.meshes.new(name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        for material in self.slots:
            mesh.materials.append(material)
        for polygon in mesh.polygons:
            polygon.use_smooth = smooth
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj


def metric_uv(bm: bmesh.types.BMesh) -> None:
    """1 UV unit = 1 m, per face: horizontal tangent, vertical/slope bitangent.

    Walls get horizontal courses (bricks, tiles), slopes are measured along
    the slope (no stretch on roofs), horizontal faces use world X/Y.
    """
    layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        if n.length < 1e-9:
            continue
        if abs(n.z) > 0.999:
            t, b = Vector((1, 0, 0)), Vector((0, 1, 0))
        else:
            t = UP.cross(n).normalized()
            b = n.cross(t).normalized()
        for loop in face.loops:
            p = loop.vert.co
            loop[layer].uv = (p.dot(t), p.dot(b))


def triangles(objects) -> int:
    total = 0
    for obj in objects:
        if obj.type == "MESH":
            total += sum(len(p.vertices) - 2 for p in obj.data.polygons)
    return total


def apply_transforms(objects) -> None:
    for obj in objects:
        if obj.type != "MESH":
            continue
        obj.data.transform(obj.matrix_world)
        obj.matrix_world = Matrix.Identity(4)


def runtime_bounds(objects) -> list[list[float]]:
    """AABB in runtime (glTF Y-up) coordinates: (x, z, -y)."""
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    for obj in objects:
        if obj.type != "MESH":
            continue
        for v in obj.data.vertices:
            w = obj.matrix_world @ v.co
            p = (w.x, w.z, -w.y)
            lo = [min(a, b) for a, b in zip(lo, p)]
            hi = [max(a, b) for a, b in zip(hi, p)]
    return [[round(v, 4) for v in lo], [round(v, 4) for v in hi]]


def export_glb(path: str, objects) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True, export_apply=True,
        export_yup=True, export_extras=True, export_cameras=False, export_lights=False,
        export_animations=False, export_materials="EXPORT", export_image_format="AUTO",
        export_texcoords=True, export_normals=True, export_tangents=False)


def save_source(path: str) -> None:
    """Editable source (.blend, compressed) — reproducible from params anyway."""
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True, copy=True)


# ------------------------------------------------------------------ preview

def render_preview(path: str, objects, size: int = 384, sun_dir=(-0.5, -0.8, 0.6)) -> bool:
    """Small Eevee preview (catalogue thumbnail). Returns False if rendering failed."""
    scene = bpy.context.scene
    lo = Vector((math.inf,) * 3)
    hi = Vector((-math.inf,) * 3)
    for obj in objects:
        if obj.type != "MESH":
            continue
        for corner in obj.bound_box:
            w = obj.matrix_world @ Vector(corner)
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
    center = (lo + hi) / 2
    radius = max((hi - lo).length / 2, 0.5)
    cam_data = bpy.data.cameras.new("wf-preview-camera")
    cam_data.lens = 50
    camera = bpy.data.objects.new("wf-preview-camera", cam_data)
    scene.collection.objects.link(camera)
    direction = Vector((1.0, -1.25, 0.8)).normalized()
    distance = radius / math.tan(cam_data.angle / 2) * 1.05
    camera.location = center + direction * distance
    camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera
    sun_data = bpy.data.lights.new("wf-preview-sun", "SUN")
    sun_data.energy = 3.0
    sun = bpy.data.objects.new("wf-preview-sun", sun_data)
    sun.rotation_euler = Vector(sun_dir).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(sun)
    world = bpy.data.worlds.new("wf-preview-world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.55, 0.62, 0.7, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.8
    scene.world = world
    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = path
    scene.view_settings.view_transform = "AgX"
    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
        scene.eevee.taa_render_samples = 16
        bpy.ops.render.render(write_still=True)
        ok = os.path.exists(path)
    except Exception as exc:  # noqa: BLE001 — a preview is optional, never fatal
        say(f"WF_WARNING preview failed: {exc}")
        ok = False
    for obj in (camera, sun):
        bpy.data.objects.remove(obj, do_unlink=True)
    return ok
