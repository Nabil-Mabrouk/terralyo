"""Stylised rendering of a real place (game look, measured layout).

The measured data stays the plan (where the roadway, the lawns, the trees and
the buildings are); the look is redrawn in a small, clean palette instead of
showing the aerial photograph, which only serves to decide (this patch is
grass) and to tint (this roof is red tiles).

Pure functions, no I/O, deterministic for given inputs.
"""

import io
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from shapely.geometry import MultiPolygon, Polygon

from app.domain.worldfactory.geo.imagery import Photo

GROUND_PX_M = 0.25
GROUND_MAX_PX = 2048
GREEN_INDEX = 14.0  # 2G − R − B above this (0–255 scale): vegetation on the photograph
GREEN_MIN = 45.0
CURB_M = 0.35

# sRGB 0–255, chosen together: warm stone, blue-grey asphalt, fresh grass.
PAVEMENT = (214, 203, 182)
ROAD = (96, 100, 112)
CURB = (238, 232, 220)
GRASS = (124, 170, 90)
PATH = (196, 176, 140)

PAVEMENT_CLASS, ROAD_CLASS, GRASS_CLASS, CURB_CLASS, PATH_CLASS = 0, 1, 2, 3, 4
CLASS_COLOURS = {PAVEMENT_CLASS: PAVEMENT, ROAD_CLASS: ROAD, GRASS_CLASS: GRASS,
                 CURB_CLASS: CURB, PATH_CLASS: PATH}
CLASS_NAMES = {PAVEMENT_CLASS: "pavement", ROAD_CLASS: "road", GRASS_CLASS: "grass",
               CURB_CLASS: "curb", PATH_CLASS: "path"}


def srgb_to_linear(colour: tuple[int, int, int]) -> tuple[float, float, float]:
    """glTF colour factors are linear; textures are sRGB."""
    def channel(c: int) -> float:
        v = c / 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in colour)
    return (round(r, 4), round(g, 4), round(b, 4))


def vegetation_mask(photo: Photo, size: int) -> np.ndarray:
    """Boolean (size × size, north up): green patches on the photograph, smoothed."""
    image = photo.image.resize((size, size), Image.Resampling.BILINEAR)
    rgb = np.asarray(image.filter(ImageFilter.BoxBlur(2)), dtype=np.float32)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mask = ((2 * g - r - b) > GREEN_INDEX) & (g > GREEN_MIN)
    smooth = Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.ModeFilter(7))
    return np.asarray(smooth) > 127


def _polygons(geom) -> list[Polygon]:
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return list(geom.geoms)
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]


def ground_texture(bbox: tuple[float, float, float, float], roads: list[tuple[object, bool]],
                   photo: Photo | None, canopy=None) -> tuple[bytes, dict]:
    """PNG of the ground over `bbox` (projected), north up.

    roads: (surface in projected coordinates, is_path) for every kept road.
    Returns (png, stats) with the share of each class in percent.
    """
    min_e, _, max_e, max_n = bbox
    size = max(64, min(GROUND_MAX_PX, math.ceil((max_e - min_e) / GROUND_PX_M)))
    res = (max_e - min_e) / size
    classes = np.full((size, size), PAVEMENT_CLASS, dtype=np.uint8)
    if photo is not None:
        lawn = vegetation_mask(photo, size)
        if canopy is not None:  # green seen from above under a tall crown: a tree, not a lawn
            from app.domain.worldfactory.geo.trees import canopy_mask
            lawn &= ~canopy_mask(canopy, size)
        classes[lawn] = GRASS_CLASS
    layer = Image.fromarray(classes)
    draw = ImageDraw.Draw(layer)
    curb = max(1, round(CURB_M / res))

    def pixels(coords) -> list[tuple[float, float]]:
        return [((e - min_e) / res, (max_n - n) / res) for e, n, *_ in coords]

    for surface, is_path in roads:
        for polygon in _polygons(surface):
            if polygon.is_empty:
                continue
            fill = PATH_CLASS if is_path else ROAD_CLASS
            draw.polygon(pixels(polygon.exterior.coords), fill=fill)
            for hole in polygon.interiors:
                draw.polygon(pixels(hole.coords), fill=PAVEMENT_CLASS)
    for surface, is_path in roads:  # curbs on top, so crossings keep a clean edge
        if is_path:
            continue
        for polygon in _polygons(surface):
            if not polygon.is_empty:
                draw.line(pixels(polygon.exterior.coords), fill=CURB_CLASS, width=curb)
    classes = np.asarray(layer)
    lut = np.zeros((256, 3), dtype=np.float32)
    for index, colour in CLASS_COLOURS.items():
        lut[index] = colour
    rgb = lut[classes].astype(np.uint8)  # flat colours: a small PNG
    out = io.BytesIO()
    Image.fromarray(rgb, "RGB").save(out, format="PNG", optimize=False, compress_level=6)
    counts = np.bincount(classes.ravel(), minlength=len(CLASS_COLOURS))
    stats = {CLASS_NAMES[i]: round(float(counts[i]) * 100 / classes.size, 1)
             for i in CLASS_COLOURS}
    return out.getvalue(), stats
