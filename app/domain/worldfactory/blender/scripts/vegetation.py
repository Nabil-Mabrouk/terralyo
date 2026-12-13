"""Trees with three levels of detail (LOD0/LOD1/LOD2 in one GLB).

plane-tree (platane: mottled bark, forked limbs, broad crown) and
small-tree (narrow crown, for tight spots). A tree is a tapered trunk, limbs
and sub-limbs as tapered cylinders, and a crown of foliage clusters
(icospheres displaced by Perlin noise, deterministic seed). Lower LODs use
fewer segments, fewer clusters and coarser spheres; each LOD is its own node
with `wf_lod_max_m` (distance up to which it is shown) in its extras. The
report gives the trunk collision box and the crown box for placement/QA.
"""

import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Matrix, Vector, noise  # noqa: E402

import _wf  # noqa: E402

params, out = _wf.parse_args()
_wf.reset_scene()
BARK = _wf.lib("wf/bark-plane")

SPECIES = {
    "plane-tree": {"trunk_h": 3.0, "trunk_r": 0.24, "limbs": 4, "limb_len": 3.6,
                   "spread": 0.62, "cluster_r": (1.2, 1.7), "leaves": "wf/leaves",
                   "crown_squash": 0.85},
    "small-tree": {"trunk_h": 2.0, "trunk_r": 0.12, "limbs": 3, "limb_len": 2.0,
                   "spread": 0.35, "cluster_r": (0.75, 1.0), "leaves": "wf/leaves-dark",
                   "crown_squash": 1.15},
}
LODS = [  # (segments, cluster subdivisions, sub-limbs, clusters per tip, max distance m)
    (10, 2, True, 3, 25.0),
    (6, 1, True, 2, 60.0),
    (4, 1, False, 1, 100000.0),
]


def limb(kit, start: Vector, direction: Vector, length: float, r0: float, r1: float,
         segments: int):
    """Tapered cylinder from `start` along `direction`."""
    result = kit.cylinder((0, 0, 0), length, r0, r1, segments, BARK, cap_ends=False)
    up = Vector((0, 1, 0))  # runtime kit: the cylinder stands on +Y from the origin
    rot = up.rotation_difference(direction.normalized()).to_matrix().to_4x4()
    verts = {v for f in result for v in f.verts}
    bmesh.ops.transform(kit.bm, matrix=Matrix.Translation(start) @ rot, verts=list(verts))
    return start + direction.normalized() * length


def cluster(kit, centre: Vector, radius: float, subdivisions: int, material, squash: float,
            seed: int):
    faces = kit.sphere(tuple(centre), radius, material, subdivisions=subdivisions,
                       scale=(1.0, squash, 1.0))
    noise.seed_set(seed)
    verts = {v for f in faces for v in f.verts}
    for v in verts:
        offset = v.co - centre
        bump = noise.noise(v.co * 0.9) * 0.28 + noise.noise(v.co * 2.3) * 0.12
        v.co = centre + offset * (1.0 + bump)


def tree(species: str, lod: tuple, seed: int):
    spec = SPECIES[species]
    segments, subdiv, sub_limbs, per_tip, _ = lod
    rng = random.Random(seed)  # same seed for every LOD: same silhouette
    kit = _wf.MeshKit(runtime=True)
    leaves = _wf.lib(spec["leaves"])
    top = limb(kit, Vector((0, 0, 0)), Vector((0, 1, 0)), spec["trunk_h"],
               spec["trunk_r"] * 1.25, spec["trunk_r"], segments)
    tips = []
    for i in range(spec["limbs"]):
        angle = 2 * math.pi * i / spec["limbs"] + rng.uniform(-0.3, 0.3)
        tilt = spec["spread"] + rng.uniform(-0.1, 0.1)
        direction = Vector((math.sin(angle) * math.sin(tilt), math.cos(tilt),
                            math.cos(angle) * math.sin(tilt)))
        length = spec["limb_len"] * rng.uniform(0.85, 1.1)
        end = limb(kit, top, direction, length, spec["trunk_r"] * 0.6, spec["trunk_r"] * 0.3,
                   max(4, segments - 2))
        tips.append(end)
        if sub_limbs:
            for side in (-1, 1):
                d2 = (direction + Vector((math.cos(angle) * 0.5 * side, 0.3,
                                          -math.sin(angle) * 0.5 * side))).normalized()
                mid = top + direction.normalized() * length * 0.6
                tips.append(limb(kit, mid, d2, length * 0.5, spec["trunk_r"] * 0.3,
                                 spec["trunk_r"] * 0.15, max(4, segments - 4)))
    r_lo, r_hi = spec["cluster_r"]
    crown_centre = sum(tips, Vector()) / len(tips)
    for index, tip in enumerate(tips):
        for k in range(per_tip):
            jitter = Vector((rng.uniform(-0.5, 0.5), rng.uniform(-0.2, 0.6),
                             rng.uniform(-0.5, 0.5))) * (k > 0)
            radius = rng.uniform(r_lo, r_hi) * (1.25 if per_tip == 1 else 1.0)
            cluster(kit, tip + jitter, radius, subdiv, leaves, spec["crown_squash"],
                    seed + index * 7 + k)
    cluster(kit, crown_centre + Vector((0, 0.6, 0)), r_hi * 1.3, subdiv, leaves,
            spec["crown_squash"], seed + 999)
    return kit


assets = {}
species_list = list(dict.fromkeys(params["species"]))
for s_index, species in enumerate(species_list):
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    objects = []
    lod_info = []
    for level, lod in enumerate(LODS):
        _wf.progress((s_index + level / 3) / len(species_list), f"{species} LOD{level}")
        kit = tree(species, lod, int(params["seed"]) + s_index * 101)
        obj = kit.to_object(f"LOD{level}", runtime=True, smooth=True, merge=False)
        obj["wf_lod_max_m"] = lod[4]
        objects.append(obj)
        lod_info.append({"level": level, "triangles": _wf.triangles([obj]),
                         "max_distance_m": lod[4]})
    _wf.export_glb(os.path.join(out, f"{species}.glb"), objects)
    files = {"runtime": f"{species}.glb"}
    for obj in objects[1:]:
        obj.hide_render = True
    if _wf.render_preview(os.path.join(out, f"{species}.png"), objects[:1], size=256):
        files["preview"] = f"{species}.png"
    bounds = _wf.runtime_bounds(objects[:1])
    spec = SPECIES[species]
    trunk_w = spec["trunk_r"] * 2.6
    assets[species] = {
        "files": files, "bounds_m": bounds,
        "triangles": lod_info[0]["triangles"], "lods": lod_info,
        "materials": sorted({m.name for o in objects for m in o.data.materials}),
        "collision": {"shape": "box", "center": [0.0, spec["trunk_h"] / 2, 0.0],
                      "size": [round(trunk_w, 3), spec["trunk_h"], round(trunk_w, 3)]},
        "crown_m": {"min": bounds[0], "max": bounds[1],
                    "radius": round(max(-bounds[0][0], bounds[1][0], -bounds[0][2],
                                        bounds[1][2]), 3)},
        "footprint_m": [round(trunk_w, 3), round(trunk_w, 3)],
    }
_wf.progress(1.0, "terminé")
_wf.write_report(out, {"script": "vegetation", "assets": assets})
