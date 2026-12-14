"""Stylised facades: pieces of a Blender-built kit placed on the real walls.

The kit (`kit/stylized-kit.glb`) is modelled once with the pinned Blender by
`tools/blender/stylized_kit.py` and committed with the code: building a
place never runs Blender. Each piece is authored at the origin, x along the
wall, y up, z out of the wall; this module copies the pieces it needs onto
every open wall (windows per bay and per floor, a door, shopfronts on
commercial ground floors, a string course and a cornice), recoloured per
building.

What is measured stays measured: walls, floors, party walls and roof heights
come from BD TOPO. The facade layout and the colours are fictional: a
regional palette (warm ochres in the south, cream stone in the north) chosen
per building from its identifier, so a place is always drawn the same way.
"""

import hashlib
import math
import struct
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import TypeVar

from app.domain.worldfactory.generators.glb import Material, MeshPart, parse_glb
from app.domain.worldfactory.geo.stylize import srgb_to_linear

T = TypeVar("T")
KIT_PATH = Path(__file__).parent / "kit" / "stylized-kit.glb"
KIT_SCRIPT = "tools/blender/stylized_kit.py"
FACADE_VERSION = "1.0.0"  # assembly rules: part of every dressed building's params
SOUTH_N = 6_450_000  # Lambert-93 northing below which the warm palette is used
MAX_TRIANGLES = 12000  # per building: past it, plain windows; past twice, no more windows

WALLS_NORTH = [(236, 226, 204), (228, 214, 188), (240, 232, 214), (220, 208, 186),
               (232, 220, 200)]
WALLS_SOUTH = [(232, 196, 160), (222, 172, 138), (238, 214, 176), (214, 160, 128),
               (240, 222, 190)]
WALL_CODES = {  # land-registry wall codes, drawn in the game palette
    "1": [(232, 220, 196), (226, 212, 186)],
    "2": [(196, 158, 118), (184, 146, 108)],
    "3": [(206, 204, 198), (196, 194, 188)],
    "4": [(190, 102, 74), (176, 92, 66), (198, 116, 84)],
    "5": None,  # rendered (enduit): the regional palette
    "6": [(156, 108, 74)],
}
SHUTTERS = [(66, 112, 128), (92, 132, 86), (168, 72, 62), (214, 204, 184), (84, 94, 128),
            (120, 150, 160)]
AWNINGS = [(176, 48, 44), (40, 92, 70), (36, 70, 120), (196, 130, 40), (110, 40, 70)]
ROOFS = {  # stylised roof colours, and the classes a photographed roof is matched to
    "tuiles": (190, 98, 70),
    "ardoises": (88, 96, 114),
    "zinc": (156, 166, 174),
    "toit plat": (178, 174, 166),
}
ROOF_CODES = {"1": "tuiles", "2": "ardoises", "3": "zinc", "4": "toit plat"}


def stylized_material(name: str, colour: tuple[int, int, int], roughness: float = 0.85,
                      metallic: float = 0.0) -> Material:
    return Material((*srgb_to_linear(colour), 1.0), roughness, metallic, name=name)


def _pick(seed: str, choices: list[T], salt: str) -> T:
    digest = hashlib.sha256(f"{salt}:{seed}".encode()).digest()
    return choices[digest[0] % len(choices)]


@dataclass
class Look:
    """Colours of one building (fictional, deterministic from its identifier)."""
    wall: tuple[int, int, int]
    shutter: tuple[int, int, int]
    awning: tuple[int, int, int]
    window: str  # kit piece used for upper-floor windows
    region: str

    @property
    def wall_material(self) -> Material:
        return stylized_material("geo-wall-stylized", self.wall, 0.9)


def look(feature_id: str, wall_code, northing: float, floors: int) -> Look:
    region = "sud" if northing < SOUTH_N else "nord"
    digits = [d for d in str(wall_code or "") if d.isdigit() and d != "0"]
    palette = WALL_CODES.get(digits[0]) if digits else None
    if not palette:
        palette = WALLS_SOUTH if region == "sud" else WALLS_NORTH
    if floors >= 4:
        window = "window-rail"  # tall city blocks: French windows with railings
    else:
        window = _pick(feature_id, ["window-shutters", "window-shutters", "window"], "window")
    return Look(_pick(feature_id, palette, "wall"), _pick(feature_id, SHUTTERS, "shutter"),
                _pick(feature_id, AWNINGS, "awning"), window, region)


def roof_class(colour: tuple[float, float, float]) -> str:
    """Nearest stylised roof class for a photographed roof colour (sRGB 0-255)."""
    r, g, b = colour
    warm = r - b
    if warm > 28 and r > 110:
        return "tuiles"
    brightness = (r + g + b) / 3
    if brightness < 105:
        return "ardoises"
    if brightness > 150 and abs(warm) < 18:
        return "zinc"
    return "toit plat"


# ------------------------------------------------------------------ kit


@dataclass
class _Primitive:
    material: str
    positions: list[tuple[float, float, float]]
    normals: list[tuple[float, float, float]]
    indices: list[int]


@dataclass
class Kit:
    pieces: dict[str, list[_Primitive]]
    sha256: str
    colours: dict[str, tuple[float, float, float, float]]  # kit material -> linear RGBA
    roughness: dict[str, float]

    def triangles(self, name: str) -> int:
        return sum(len(p.indices) // 3 for p in self.pieces[name])

    def width(self, name: str) -> float:
        xs = [x for p in self.pieces[name] for x, _, _ in p.positions]
        return max(xs) - min(xs)

    def height(self, name: str) -> float:
        ys = [y for p in self.pieces[name] for _, y, _ in p.positions]
        return max(ys) - min(ys)


@lru_cache(maxsize=1)
def load_kit() -> Kit:
    data = KIT_PATH.read_bytes()
    document = parse_glb(data)
    json_len = struct.unpack_from("<I", data, 12)[0]
    binary = data[28 + json_len:]

    def read(index: int, width: int) -> list:
        accessor = document["accessors"][index]
        view = document["bufferViews"][accessor["bufferView"]]
        start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        fmt = {5126: "f", 5123: "H", 5125: "I"}[accessor["componentType"]]
        values = struct.unpack_from(f"<{accessor['count'] * width}{fmt}", binary, start)
        if width == 1:
            return list(values)
        return [tuple(values[i:i + width]) for i in range(0, len(values), width)]

    materials = document["materials"]
    pieces: dict[str, list[_Primitive]] = {}
    for node in document["nodes"]:
        if set(node) - {"mesh", "name"}:
            raise ValueError("kit pieces must be authored without node transforms")
        prims = []
        for primitive in document["meshes"][node["mesh"]]["primitives"]:
            attributes = primitive["attributes"]
            positions = read(attributes["POSITION"], 3)
            normals = read(attributes["NORMAL"], 3)
            indices = read(primitive["indices"], 1)
            kept: list[int] = []
            for i in range(0, len(indices), 3):  # faces against the wall are never seen
                tri = indices[i:i + 3]
                if all(positions[k][2] < 1e-3 and normals[k][2] < -0.9 for k in tri):
                    continue
                kept.extend(tri)
            prims.append(_Primitive(materials[primitive["material"]]["name"],
                                    positions, normals, kept))
        pieces[node["name"]] = prims
    colours = {m["name"]: tuple(m.get("pbrMetallicRoughness", {}).get(
        "baseColorFactor", [1, 1, 1, 1])) for m in materials}
    roughness = {m["name"]: m.get("pbrMetallicRoughness", {}).get("roughnessFactor", 0.8)
                 for m in materials}
    return Kit(pieces, hashlib.sha256(data).hexdigest(), colours, roughness)


# ------------------------------------------------------------------ assembly


@dataclass
class Assembly:
    """Kit pieces copied into a building's frame, merged per material."""
    kit: Kit
    look: Look
    positions: dict[str, list[float]] = field(default_factory=dict)
    normals: dict[str, list[float]] = field(default_factory=dict)
    indices: dict[str, list[int]] = field(default_factory=dict)
    pieces: dict[str, int] = field(default_factory=dict)
    triangles: int = 0

    def place(self, name: str, origin: tuple[float, float, float], along: tuple[float, float],
              out: tuple[float, float], scale: tuple[float, float] = (1.0, 1.0)) -> None:
        """Copy piece `name`: its x along -`along` (keeps the winding: x × y = out),
        y up, z along `out`, scaled by `scale` along x and y."""
        ox, oy, oz = origin
        ax, az = -along[0], -along[1]
        nx, nz = out
        sx, sy = scale
        for prim in self.kit.pieces[name]:
            pos = self.positions.setdefault(prim.material, [])
            nrm = self.normals.setdefault(prim.material, [])
            idx = self.indices.setdefault(prim.material, [])
            base = len(pos) // 3
            for (px, py, pz), (qx, qy, qz) in zip(prim.positions, prim.normals):
                px, py = px * sx, py * sy
                pos.extend((round(ox + ax * px + nx * pz, 4), round(oy + py, 4),
                            round(oz + az * px + nz * pz, 4)))
                qx, qy = qx / sx, qy / sy  # normals take the inverse scale
                wx, wy, wz = ax * qx + nx * qz, qy, az * qx + nz * qz
                length = math.sqrt(wx * wx + wy * wy + wz * wz) or 1.0
                nrm.extend((round(wx / length, 5), round(wy / length, 5), round(wz / length, 5)))
            idx.extend(base + i for i in prim.indices)
        self.pieces[name] = self.pieces.get(name, 0) + 1
        self.triangles += self.kit.triangles(name)

    def material(self, name: str) -> Material:
        colour = self.kit.colours.get(name, (1.0, 1.0, 1.0, 1.0))
        if name == "kit/shutter":
            colour = (*srgb_to_linear(self.look.shutter), 1.0)
        elif name == "kit/awning-a":
            colour = (*srgb_to_linear(self.look.awning), 1.0)
        elif name == "kit/cornice":
            light = tuple(min(255, int(c * 1.06) + 6) for c in self.look.wall)
            colour = (*srgb_to_linear(light), 1.0)  # type: ignore[arg-type]
        return Material(tuple(colour), self.kit.roughness.get(name, 0.8),  # type: ignore[arg-type]
                        name=name)

    def parts(self) -> list[MeshPart]:
        return [MeshPart(self.positions[m], self.normals[m], self.indices[m], self.material(m),
                         m.replace("kit/", "facade-"))
                for m in sorted(self.positions) if self.indices[m]]



def window_for(look_: Look, floor: int, floors: int) -> str:
    """Kit window of a floor. Tall city blocks get French windows with a railing
    on the 2nd floor and, from six floors, the 5th (the continuous balconies of
    Parisian blocks); plain windows elsewhere."""
    if look_.window != "window-rail":
        return look_.window
    rails = {2} | ({5} if floors >= 6 else set())
    return "window-rail" if floor in rails else "window"


def within_budget(look_: Look, kit: Kit, walls: list[tuple[float, float]], floors: int,
                  bay_m: float) -> Look:
    """The same look with plain windows when its own would exceed MAX_TRIANGLES.

    `walls`: (length, storey height) of the open walls. Decided per building,
    so a facade never mixes window kinds."""
    bays = sum(max(1, int(length / bay_m)) for length, storey in walls
               if length >= 2.2 and storey >= 2.2)
    if bays * sum(kit.triangles(window_for(look_, f, floors)) for f in range(1, floors)) \
            <= MAX_TRIANGLES:
        return look_
    return Look(look_.wall, look_.shutter, look_.awning, "window", look_.region)


def dress_wall(assembly: Assembly, a: tuple[float, float], b: tuple[float, float],
               ground_y: float, top: float, floors: int, shop: bool, door: bool,
               bay_m: float) -> bool:
    """Place the pieces of one open wall. False when it is too short or too low."""
    (ax, az), (bx, bz) = a, b
    length = math.hypot(bx - ax, bz - az)
    if length < 2.2 or floors <= 0:
        return False
    storey = (top - ground_y) / floors
    if storey < 2.2:
        return False
    ux, uz = (bx - ax) / length, (bz - az) / length
    out = (uz, -ux)  # same outward normal as the walls in geo/detail.py
    bays = max(1, int(length / bay_m))
    pitch = length / bays
    kit = assembly.kit

    def at(s: float, y: float) -> tuple[float, float, float]:
        return (ax + ux * s, y, az + uz * s)

    def fit(name: str, room: float) -> tuple[float, float]:
        """Scale so the piece fits a bay (x) and a storey (y), never enlarged."""
        return (min(1.0, (pitch - 0.2) / kit.width(name)), min(1.0, room / kit.height(name)))

    door_bay = bays // 2 if door and not shop else None
    for floor in range(floors):
        base = ground_y + floor * storey
        for k in range(bays):
            centre = (k + 0.5) * pitch
            if floor == 0 and shop:
                assembly.place("shop", at(centre, base), (ux, uz), out,
                               fit("shop", storey - 0.25))
                continue
            if floor == 0 and k == door_bay:
                assembly.place("door", at(centre, base), (ux, uz), out,
                               fit("door", storey - 0.3))
                continue
            name = window_for(assembly.look, floor, floors)
            if assembly.triangles >= 2 * MAX_TRIANGLES:
                continue  # safety net: `within_budget` normally keeps far below
            sill = min(0.9, storey * 0.3)
            if storey - sill - 0.3 < 0.6:
                continue
            if name == "window-rail":
                sill = 0.15  # French window down to the floor, behind its railing
            assembly.place(name, at(centre, base + sill), (ux, uz), out,
                           fit(name, storey - sill - 0.3))
    if floors >= 2:
        assembly.place("string-course", at(length / 2, ground_y + storey), (ux, uz), out,
                       (length, 1.0))
    assembly.place("cornice", at(length / 2, top), (ux, uz), out, (length, 1.0))
    return True
