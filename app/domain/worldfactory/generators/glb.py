"""Minimal deterministic glTF 2.0 binary (GLB) writer — no third-party library.

Geometry is in metres, Y-up, +X right, -Z forward (glTF convention, which is
also the project convention). Output bytes are a pure function of the inputs
(sorted JSON keys, fixed generator string) so identical inputs dedupe in CAS.
"""

import json
import struct
from dataclasses import dataclass, field

GENERATOR = "terralyo-worldfactory glb 1"

_ARRAY_BUFFER = 34962
_ELEMENT_ARRAY_BUFFER = 34963
_FLOAT = 5126
_UNSIGNED_SHORT = 5123
_UNSIGNED_INT = 5125
_LINEAR = 9729
_LINEAR_MIPMAP_LINEAR = 9987
_CLAMP_TO_EDGE = 33071


@dataclass
class Material:
    base_color: tuple[float, float, float, float]
    roughness: float = 0.9
    metallic: float = 0.0
    name: str = "material"
    # Embedded base colour image (JPEG or PNG bytes), sampled with TEXCOORD_0.
    texture: bytes | None = None
    texture_mime: str = "image/jpeg"
    # glTF alphaMode: None keeps the default (OPAQUE), "BLEND" uses base_color alpha.
    alpha_mode: str | None = None


@dataclass
class MeshPart:
    positions: list[float]
    normals: list[float]
    indices: list[int]
    material: Material
    name: str = "part"
    uvs: list[float] | None = None  # TEXCOORD_0 (metres: 1 UV = 1 m), optional


@dataclass
class MeshBuilder:
    parts: list[MeshPart] = field(default_factory=list)

    def add_box(self, center: tuple[float, float, float], size: tuple[float, float, float],
                material: Material, name: str = "box") -> None:
        cx, cy, cz = center
        hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
        faces = [
            ((1, 0, 0), [(hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz), (hx, -hy, hz)]),
            ((-1, 0, 0), [(-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz), (-hx, -hy, -hz)]),
            ((0, 1, 0), [(-hx, hy, -hz), (-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz)]),
            ((0, -1, 0), [(-hx, -hy, hz), (-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz)]),
            ((0, 0, 1), [(hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz), (-hx, -hy, hz)]),
            ((0, 0, -1), [(-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz), (hx, -hy, -hz)]),
        ]
        positions: list[float] = []
        normals: list[float] = []
        indices: list[int] = []
        for i, (normal, vertices) in enumerate(faces):
            for x, y, z in vertices:
                positions.extend((x + cx, y + cy, z + cz))
                normals.extend(normal)
            b = i * 4
            indices.extend((b, b + 1, b + 2, b, b + 2, b + 3))
        self.parts.append(MeshPart(positions, normals, indices, material, name))

    def add_gable_roof(self, center: tuple[float, float, float], width: float, depth: float,
                       height: float, material: Material, name: str = "roof") -> None:
        """Symmetric gable roof, ridge along Z. `center` is the eave-level centre."""
        cx, cy, cz = center
        hw, hd = width / 2, depth / 2
        a = (cx - hw, cy, cz - hd)
        b = (cx + hw, cy, cz - hd)
        c = (cx + hw, cy, cz + hd)
        d = (cx - hw, cy, cz + hd)
        r1 = (cx, cy + height, cz - hd)
        r2 = (cx, cy + height, cz + hd)
        tris = [
            (d, c, r2), (a, r1, b),  # gables (front +Z, back -Z)
        ]
        quads = [(a, d, r2, r1), (c, b, r1, r2)]  # left / right slopes
        positions: list[float] = []
        normals: list[float] = []
        indices: list[int] = []

        def normal_of(p0, p1, p2):
            ux, uy, uz = (p1[i] - p0[i] for i in range(3))
            vx, vy, vz = (p2[i] - p0[i] for i in range(3))
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            length = (nx * nx + ny * ny + nz * nz) ** 0.5 or 1.0
            return (nx / length, ny / length, nz / length)

        for tri in tris:
            n = normal_of(*tri)
            base = len(positions) // 3
            for p in tri:
                positions.extend(p)
                normals.extend(n)
            indices.extend((base, base + 1, base + 2))
        for quad in quads:
            n = normal_of(quad[0], quad[1], quad[2])
            base = len(positions) // 3
            for p in quad:
                positions.extend(p)
                normals.extend(n)
            indices.extend((base, base + 1, base + 2, base, base + 2, base + 3))
        self.parts.append(MeshPart(positions, normals, indices, material, name))

    def to_glb(self) -> bytes:
        return encode_glb(self.parts)


def _bounds(values: list[float]) -> tuple[list[float], list[float]]:
    xs, ys, zs = values[0::3], values[1::3], values[2::3]
    return [min(xs), min(ys), min(zs)], [max(xs), max(ys), max(zs)]


def encode_glb(parts: list[MeshPart]) -> bytes:
    if not parts:
        raise ValueError("a GLB needs at least one mesh part")
    materials: list[Material] = []
    material_index: dict[tuple, int] = {}
    binary = bytearray()
    views: list[dict] = []
    accessors: list[dict] = []
    primitives: list[dict] = []

    def add_view(data: bytes, target: int) -> int:
        while len(binary) % 4:
            binary.append(0)
        views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(data),
                      "target": target})
        binary.extend(data)
        return len(views) - 1

    for part in parts:
        key = (part.material.name, part.material.base_color, part.material.roughness,
               part.material.metallic, part.material.texture, part.material.alpha_mode)
        if part.material.texture is not None and part.uvs is None:
            raise ValueError("a textured material needs uvs")
        if key not in material_index:
            material_index[key] = len(materials)
            materials.append(part.material)
        vertex_count = len(part.positions) // 3
        pos_view = add_view(struct.pack(f"<{len(part.positions)}f", *part.positions),
                            _ARRAY_BUFFER)
        lo, hi = _bounds(part.positions)
        accessors.append({"bufferView": pos_view, "componentType": _FLOAT, "count": vertex_count,
                          "type": "VEC3", "min": lo, "max": hi})
        pos_acc = len(accessors) - 1
        nrm_view = add_view(struct.pack(f"<{len(part.normals)}f", *part.normals), _ARRAY_BUFFER)
        accessors.append({"bufferView": nrm_view, "componentType": _FLOAT, "count": vertex_count,
                          "type": "VEC3"})
        nrm_acc = len(accessors) - 1
        attributes = {"POSITION": pos_acc, "NORMAL": nrm_acc}
        if part.uvs is not None:
            if len(part.uvs) != vertex_count * 2:
                raise ValueError("uvs must hold two values per vertex")
            uv_view = add_view(struct.pack(f"<{len(part.uvs)}f", *part.uvs), _ARRAY_BUFFER)
            accessors.append({"bufferView": uv_view, "componentType": _FLOAT,
                              "count": vertex_count, "type": "VEC2"})
            attributes["TEXCOORD_0"] = len(accessors) - 1
        if vertex_count <= 65535:
            idx = struct.pack(f"<{len(part.indices)}H", *part.indices)
            component = _UNSIGNED_SHORT
        else:
            idx = struct.pack(f"<{len(part.indices)}I", *part.indices)
            component = _UNSIGNED_INT
        idx_view = add_view(idx, _ELEMENT_ARRAY_BUFFER)
        accessors.append({"bufferView": idx_view, "componentType": component,
                          "count": len(part.indices), "type": "SCALAR"})
        primitives.append({"attributes": attributes,
                           "indices": len(accessors) - 1,
                           "material": material_index[key]})
    images: list[dict] = []
    material_docs: list[dict] = []
    for m in materials:
        pbr: dict = {"baseColorFactor": list(m.base_color), "metallicFactor": m.metallic,
                     "roughnessFactor": m.roughness}
        if m.texture is not None:
            while len(binary) % 4:
                binary.append(0)
            views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(m.texture)})
            binary.extend(m.texture)
            images.append({"bufferView": len(views) - 1, "mimeType": m.texture_mime})
            pbr["baseColorTexture"] = {"index": len(images) - 1}
        doc: dict = {"name": m.name, "pbrMetallicRoughness": pbr}
        if m.alpha_mode:
            doc["alphaMode"] = m.alpha_mode
        material_docs.append(doc)
    while len(binary) % 4:
        binary.append(0)

    document = {
        "asset": {"version": "2.0", "generator": GENERATOR},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": primitives}],
        "materials": material_docs,
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": views,
        "accessors": accessors,
    }
    if images:
        document["images"] = images
        document["samplers"] = [{"magFilter": _LINEAR, "minFilter": _LINEAR_MIPMAP_LINEAR,
                                 "wrapS": _CLAMP_TO_EDGE, "wrapT": _CLAMP_TO_EDGE}]
        document["textures"] = [{"sampler": 0, "source": i} for i in range(len(images))]
    json_chunk = json.dumps(document, separators=(",", ":"), sort_keys=True).encode()
    json_chunk += b" " * (-len(json_chunk) % 4)
    total = 12 + 8 + len(json_chunk) + 8 + len(binary)
    return (
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<I4s", len(json_chunk), b"JSON") + json_chunk
        + struct.pack("<I4s", len(binary), b"BIN\0") + bytes(binary)
    )


def parse_glb(data: bytes) -> dict:
    """Structural check used by tests and the blob validator: returns JSON doc."""
    magic, version, total = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2 or total != len(data):
        raise ValueError("not a glTF 2.0 binary")
    json_len, json_type = struct.unpack_from("<I4s", data, 12)
    if json_type != b"JSON":
        raise ValueError("first chunk must be JSON")
    document = json.loads(data[20:20 + json_len])
    offset = 20 + json_len
    bin_len, bin_type = struct.unpack_from("<I4s", data, offset)
    if bin_type != b"BIN\0" or bin_len < document["buffers"][0]["byteLength"]:
        raise ValueError("invalid BIN chunk")
    for buffer in document["buffers"]:
        if "uri" in buffer:
            raise ValueError("external buffer URIs are not allowed")
    for image in document.get("images", []):
        if "uri" in image:
            raise ValueError("external image URIs are not allowed")
    return document


def read_triangles(data: bytes) -> list[tuple[tuple[float, ...], ...]] | None:
    """Triangles of a GLB written by encode_glb (one node, no node transform).

    Returns None for any other layout (node transforms, several nodes, sparse
    or non-float positions): callers then fall back to bounding boxes.
    """
    document = parse_glb(data)
    nodes = document.get("nodes") or []
    if len(nodes) != 1 or set(nodes[0]) - {"mesh", "name"}:
        return None
    json_len = struct.unpack_from("<I", data, 12)[0]
    binary = data[28 + json_len:]

    def view_bytes(accessor: dict) -> bytes:
        view = document["bufferViews"][accessor["bufferView"]]
        start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        return binary[start:start + view["byteLength"]]

    triangles = []
    for mesh in document.get("meshes", []):
        for primitive in mesh["primitives"]:
            if primitive.get("mode", 4) != 4 or "indices" not in primitive:
                return None
            pos = document["accessors"][primitive["attributes"]["POSITION"]]
            idx = document["accessors"][primitive["indices"]]
            if pos["componentType"] != _FLOAT or pos["type"] != "VEC3" or "sparse" in pos:
                return None
            fmt = {_UNSIGNED_SHORT: "H", _UNSIGNED_INT: "I"}.get(idx["componentType"])
            if fmt is None:
                return None
            positions = struct.unpack_from(f"<{pos['count'] * 3}f", view_bytes(pos))
            indices = struct.unpack_from(f"<{idx['count']}{fmt}", view_bytes(idx))
            for i in range(0, len(indices) - 2, 3):
                triangles.append(tuple(tuple(positions[3 * k:3 * k + 3])
                                       for k in indices[i:i + 3]))
    return triangles


def height_at(triangles, x: float, z: float) -> float | None:
    """Highest surface hit by a vertical ray at (x, z) in the triangles' frame, or None."""
    best = None
    for (ax, ay, az), (bx, by, bz), (cx, cy, cz) in triangles:
        if (x < min(ax, bx, cx) or x > max(ax, bx, cx)
                or z < min(az, bz, cz) or z > max(az, bz, cz)):
            continue
        det = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz)
        if abs(det) < 1e-12:
            continue  # vertical face: no area seen from above
        u = ((bz - cz) * (x - cx) + (cx - bx) * (z - cz)) / det
        v = ((cz - az) * (x - cx) + (ax - cx) * (z - cz)) / det
        w = 1.0 - u - v
        if min(u, v, w) < -1e-9:
            continue
        y = u * ay + v * by + w * cy
        if best is None or y > best:
            best = y
    return best


def glb_bounds(data: bytes) -> list[list[float]]:
    """Local AABB [[min], [max]] from the POSITION accessors' min/max (mesh nodes
    without transforms, as written by encode_glb)."""
    document = parse_glb(data)
    lo, hi = [float("inf")] * 3, [float("-inf")] * 3
    for mesh in document.get("meshes", []):
        for primitive in mesh["primitives"]:
            accessor = document["accessors"][primitive["attributes"]["POSITION"]]
            if "min" not in accessor or "max" not in accessor:
                raise ValueError("POSITION accessor without min/max")
            lo = [min(a, b) for a, b in zip(lo, accessor["min"])]
            hi = [max(a, b) for a, b in zip(hi, accessor["max"])]
    if lo[0] == float("inf"):
        raise ValueError("GLB without geometry")
    return [[round(v, 4) for v in lo], [round(v, 4) for v in hi]]
