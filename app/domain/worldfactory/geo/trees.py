"""Trees of a real place from the IGN LiDAR HD canopy height model (MNH).

The MNH gives, every 50 cm, the height above the ground of whatever stands
on it. Buildings are known (BD TOPO footprints): masked out. What remains
above CANOPY_M is vegetation (or a mast, a kiosk: filtered by crown area).

- tree tops: local maxima of the lightly smoothed heights, at least
  MIN_TOP_M high and TOP_WINDOW_M apart (measured);
- crown: canopy pixels within MAX_CROWN_M of a top are given to the nearest
  top; the crown radius is that of a disc of the same area (derived);
- the drawn shape (trunk, rounded crown) is stylised (estimated).

Pure functions, no I/O: deterministic for given inputs.
"""

import math
import struct
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw

from app.domain.worldfactory.generators.glb import Material, MeshPart, encode_glb
from app.domain.worldfactory.geo.stylize import srgb_to_linear

TREES_VERSION = "1.0.0"
CANOPY_M = 2.5
MIN_TOP_M = 4.0
MAX_TREE_M = 35.0  # taller tops are masts, cranes or unmapped structures, not trees
TOP_WINDOW_M = 3.5
MAX_CROWN_M = 8.0
MIN_CROWN_M2 = 3.0
BUILDING_BUFFER_M = 1.0
MAX_TREES = 1500
NODATA_BELOW = -50.0

CROWN_GREENS = [(92, 146, 70), (110, 160, 76), (78, 132, 66)]  # sRGB, stylised
TRUNK = (118, 88, 62)


@dataclass(frozen=True)
class Tree:
    e: float
    n: float
    height_m: float
    crown_radius_m: float


def parse_bil(raw: bytes, width: int, height: int) -> np.ndarray:
    """Little-endian float32 raster, north up. Raises ValueError on a size mismatch."""
    if len(raw) != width * height * 4:
        raise ValueError(f"raster de {len(raw)} o, {width * height * 4} attendus")
    values = np.frombuffer(raw, dtype="<f4").reshape(height, width).astype(np.float32)
    values[~np.isfinite(values) | (values < NODATA_BELOW)] = 0.0
    return values


def _max_filter(values: np.ndarray, radius: int) -> np.ndarray:
    padded = np.pad(values, radius, mode="constant", constant_values=-1e9)
    out = np.full_like(values, -1e9)
    h, w = values.shape
    for dr in range(-radius, radius + 1):
        for dc in range(-radius, radius + 1):
            if dr * dr + dc * dc > radius * radius:
                continue
            out = np.maximum(out, padded[radius + dr:radius + dr + h, radius + dc:radius + dc + w])
    return out


def detect(heights: np.ndarray, bbox: tuple[float, float, float, float],
           buildings: list) -> tuple[list[Tree], dict]:
    """Trees in `heights` (MNH over `bbox`, projected, north up). buildings: projected polygons."""
    rows, cols = heights.shape
    min_e, _, max_e, max_n = bbox
    res = (max_e - min_e) / cols
    mask = Image.new("L", (cols, rows), 0)
    draw = ImageDraw.Draw(mask)
    for polygon in buildings:
        grown = polygon.buffer(BUILDING_BUFFER_M)
        for part in getattr(grown, "geoms", [grown]):
            if part.is_empty:
                continue
            draw.polygon([((e - min_e) / res, (max_n - n) / res) for e, n, *_ in
                          part.exterior.coords], fill=255)
    built = np.asarray(mask) > 0
    h = np.where(built, 0.0, heights)
    smooth = h.copy()
    smooth[1:-1, 1:-1] = sum(h[1 + dr:rows - 1 + dr, 1 + dc:cols - 1 + dc]
                             for dr in (-1, 0, 1) for dc in (-1, 0, 1)) / 9.0
    window = max(1, round(TOP_WINDOW_M / 2 / res))
    peaks = (smooth >= _max_filter(smooth, window)) & (smooth >= MIN_TOP_M)
    top_r, top_c = np.nonzero(peaks)
    order = np.argsort(-smooth[top_r, top_c], kind="stable")[:MAX_TREES * 2]
    top_r, top_c = top_r[order], top_c[order]
    canopy_r, canopy_c = np.nonzero(h > CANOPY_M)
    stats = {"canopy_m2": round(len(canopy_r) * res * res, 1), "tops": int(len(top_r)),
             "rejected_small": 0}
    if len(top_r) == 0:
        return [], {**stats, "trees": 0}
    owner = np.full(len(canopy_r), -1, dtype=np.int64)
    best = np.full(len(canopy_r), np.inf)
    limit = (MAX_CROWN_M / res) ** 2
    for start in range(0, len(top_r), 256):  # bounded memory: pixels × 256 tops
        tr = top_r[start:start + 256][None, :]
        tc = top_c[start:start + 256][None, :]
        d = (canopy_r[:, None] - tr) ** 2 + (canopy_c[:, None] - tc) ** 2
        local = d.argmin(axis=1)
        value = d[np.arange(len(canopy_r)), local]
        better = (value < best) & (value <= limit)
        best[better] = value[better]
        owner[better] = local[better] + start
    areas = np.bincount(owner[owner >= 0], minlength=len(top_r)) * res * res
    trees: list[Tree] = []
    stats["rejected_tall"] = 0
    for i in range(len(top_r)):
        if float(h[top_r[i], top_c[i]]) > MAX_TREE_M:
            stats["rejected_tall"] += 1
            continue
        if areas[i] < MIN_CROWN_M2:
            stats["rejected_small"] += 1
            continue
        r, c = int(top_r[i]), int(top_c[i])
        trees.append(Tree(
            e=round(min_e + (c + 0.5) * res, 2), n=round(max_n - (r + 0.5) * res, 2),
            height_m=round(float(h[r, c]), 2),
            crown_radius_m=round(min(MAX_CROWN_M, math.sqrt(areas[i] / math.pi)), 2)))
        if len(trees) >= MAX_TREES:
            break
    trees.sort(key=lambda t: (t.e, t.n))
    stats["trees"] = len(trees)
    return trees, stats


def canopy_mask(heights: np.ndarray, size: int) -> np.ndarray:
    """Boolean (size × size): vegetation taller than CANOPY_M (seen from above: crowns)."""
    image = Image.fromarray(((heights > CANOPY_M) * 255).astype(np.uint8))
    return np.asarray(image.resize((size, size), Image.Resampling.NEAREST)) > 127


# --------------------------------------------------------------------- geometry

def _icosphere() -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    t = (1 + math.sqrt(5)) / 2
    verts = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t),
             (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4),
             (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8),
             (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    verts = [tuple(c / math.sqrt(sum(v * v for v in p)) for c in p) for p in verts]
    cache: dict[tuple[int, int], int] = {}

    def mid(a: int, b: int) -> int:
        key = (min(a, b), max(a, b))
        if key not in cache:
            p = [(verts[a][i] + verts[b][i]) / 2 for i in range(3)]
            length = math.sqrt(sum(v * v for v in p))
            verts.append(tuple(v / length for v in p))
            cache[key] = len(verts) - 1
        return cache[key]
    out = []
    for a, b, c in faces:  # one subdivision: 80 faces, round but faceted
        ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
        out += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
    return verts, out


_SPHERE = _icosphere()


class _Flat:
    """Flat-shaded triangles (one normal per face): the faceted, stylised look."""

    def __init__(self) -> None:
        self.positions: list[float] = []
        self.normals: list[float] = []
        self.indices: list[int] = []

    def tri(self, a, b, c, outward=None) -> None:
        """Counter-clockwise = front (glTF); `outward` flips the winding when needed."""
        u = [b[i] - a[i] for i in range(3)]
        v = [c[i] - a[i] for i in range(3)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        length = math.sqrt(sum(x * x for x in n))
        if length < 1e-12:
            return
        if outward is not None and sum(n[i] * outward[i] for i in range(3)) < 0:
            b, c = c, b
            n = (-n[0], -n[1], -n[2])
        base = len(self.positions) // 3
        for p in (a, b, c):
            self.positions.extend(round(x, 3) for x in p)
            self.normals.extend(round(x / length, 4) for x in n)
        self.indices.extend((base, base + 1, base + 2))


def trees_glb(trees: list[Tree], ground, origin_e: float, origin_n: float) -> bytes | None:
    """One mesh for all trees, in the world's local frame (x east, z south).

    ground(x, z) gives the terrain height. Crown colour varies per tree
    (hash of its position), from a small stylised palette."""
    if not trees:
        return None
    crowns = [_Flat() for _ in CROWN_GREENS]
    trunk = _Flat()
    verts, faces = _SPHERE
    for tree in trees:
        x, z = tree.e - origin_e, -(tree.n - origin_n)
        y0 = ground(x, z)
        r = tree.crown_radius_m
        base = tree.height_m * 0.35
        half_h = (tree.height_m - base) / 2
        cy = y0 + base + half_h
        seed = struct.unpack("<I", struct.pack("<f", tree.e * 7.0 + tree.n))[0]
        crown = crowns[seed % len(crowns)]
        points = [(x + vx * r, cy + vy * half_h, z + vz * r) for vx, vy, vz in verts]
        for a, b, c in faces:
            centre = [(verts[a][i] + verts[b][i] + verts[c][i]) for i in range(3)]
            crown.tri(points[a], points[b], points[c], centre)
        tr = min(0.45, max(0.12, r * 0.08))
        ring = [(x + tr * math.cos(k * math.pi / 3), z + tr * math.sin(k * math.pi / 3))
                for k in range(6)]
        top = y0 + base + half_h * 0.3
        for k in range(6):
            (ax, az), (bx, bz) = ring[k], ring[(k + 1) % 6]
            out = ((ax + bx) / 2 - x, 0.0, (az + bz) / 2 - z)
            trunk.tri((ax, y0 - 0.2, az), (bx, top, bz), (bx, y0 - 0.2, bz), out)
            trunk.tri((ax, y0 - 0.2, az), (ax, top, az), (bx, top, bz), out)
    parts = []
    for i, mesh in enumerate(crowns):
        if mesh.indices:
            r_, g_, b_ = srgb_to_linear(CROWN_GREENS[i])
            parts.append(MeshPart(mesh.positions, mesh.normals, mesh.indices,
                                  Material((r_, g_, b_, 1.0), roughness=0.85,
                                           name=f"geo-tree-crown-{i}"), f"crowns-{i}"))
    r_, g_, b_ = srgb_to_linear(TRUNK)
    parts.append(MeshPart(trunk.positions, trunk.normals, trunk.indices,
                          Material((r_, g_, b_, 1.0), roughness=0.9, name="geo-tree-trunk"),
                          "trunks"))
    return encode_glb(parts)
