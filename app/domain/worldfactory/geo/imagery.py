"""Aerial photograph (BD ORTHO) on roofs: lean of the buildings and roof crops.

The BD ORTHO is an orthophoto of the ground, not a "true ortho": a roof at
height h appears shifted from its footprint by about k·h, where k (metres of
shift per metre of height) depends on where the camera was. Over an area of a
few hundred metres k is close to constant, so it is measured once from the
photograph itself: the outlines of the buildings' open facades, raised by k·h,
should fall on the strongest edges of the image (roof edges). The k that
maximises the edge strength along every outline wins; it is kept only when it
clearly beats k = 0, otherwise the lean is deemed not measurable and taken as 0.

Each roof then gets its own crop of the photograph, sampled at its shifted
position, so a roof shows its real tiles, skylights and terraces.
"""

import io
import math
from dataclasses import dataclass

import numpy as np
from PIL import Image

LEAN_MAX = 0.6  # |k| at most 0.6 m per m (31°): beyond, not an aerial survey
COARSE_STEP = 0.02
FINE_STEP = 0.002
MIN_GAIN = 1.03  # edge strength at the best k over k = 0
MIN_POINTS = 200  # outline samples needed to measure the lean
MIN_HEIGHT_M = 4.0  # low buildings barely move: they say nothing about k
SAMPLE_M = 0.5
ROOF_MARGIN_M = 0.5
ROOF_PX_MAX = 512
JPEG_QUALITY = 85


@dataclass
class Photo:
    image: Image.Image  # RGB
    bbox: tuple[float, float, float, float]  # projected min_e, min_n, max_e, max_n

    @property
    def width(self) -> int:
        return self.image.size[0]

    @property
    def height(self) -> int:
        return self.image.size[1]

    @property
    def res_e(self) -> float:
        return (self.bbox[2] - self.bbox[0]) / self.width

    @property
    def res_n(self) -> float:
        return (self.bbox[3] - self.bbox[1]) / self.height


@dataclass(frozen=True)
class Lean:
    ke: float  # metres of shift east per metre of height
    kn: float  # metres of shift north per metre of height
    gain: float  # edge strength at (ke, kn) / at (0, 0)
    points: int
    measured: bool

    @property
    def degrees(self) -> float:
        return math.degrees(math.atan(math.hypot(self.ke, self.kn)))

    def shift(self, height_m: float) -> tuple[float, float]:
        return self.ke * height_m, self.kn * height_m

    def describe(self) -> str:
        if not self.measured:
            return (f"inclinaison des bâtiments non mesurable sur la photo ({self.points} points "
                    "de contour) : supposée nulle")
        bearing = (math.degrees(math.atan2(self.ke, self.kn)) + 360) % 360
        return (f"toits recalés de {math.hypot(self.ke, self.kn):.2f} m par mètre de hauteur "
                f"vers {bearing:.0f}° (inclinaison de la prise de vue mesurée sur "
                f"{self.points} points de contour)")


def decode(jpeg: bytes, bbox) -> Photo:
    """Raises ValueError when the bytes are not a decodable image."""
    try:
        image = Image.open(io.BytesIO(jpeg))
        image.load()
    except Exception as exc:  # Pillow raises several types for broken data
        raise ValueError(f"photo illisible ({type(exc).__name__})") from exc
    min_e, min_n, max_e, max_n = (float(v) for v in bbox)
    return Photo(image.convert("RGB"), (min_e, min_n, max_e, max_n))


def _edges(photo: Photo) -> np.ndarray:
    gray = np.asarray(photo.image, dtype=np.float32).mean(axis=2)
    gx = np.zeros_like(gray)
    gy = np.zeros_like(gray)
    gx[:, 1:-1] = gray[:, 2:] - gray[:, :-2]
    gy[1:-1, :] = gray[2:, :] - gray[:-2, :]
    magnitude = np.hypot(gx, gy)
    smooth = magnitude.copy()  # 3 × 3 box: tolerate a pixel of misregistration
    smooth[1:-1, 1:-1] = sum(magnitude[1 + dr:magnitude.shape[0] - 1 + dr,
                                       1 + dc:magnitude.shape[1] - 1 + dc]
                             for dr in (-1, 0, 1) for dc in (-1, 0, 1)) / 9.0
    return smooth


def estimate_lean(photo: Photo, samples: list[tuple[float, float, float]]) -> Lean:
    """samples: (e, n, height above ground) along the open facades' feet."""
    if len(samples) < MIN_POINTS:
        return Lean(0.0, 0.0, 1.0, len(samples), False)
    edges = _edges(photo)
    e, n, h = (np.array(v, dtype=np.float64) for v in zip(*samples))
    min_e, _, _, max_n = photo.bbox

    def score(ke: float, kn: float) -> float:
        col = np.floor((e + ke * h - min_e) / photo.res_e).astype(np.int64)
        row = np.floor((max_n - (n + kn * h)) / photo.res_n).astype(np.int64)
        inside = (col >= 0) & (col < photo.width) & (row >= 0) & (row < photo.height)
        if inside.sum() < len(samples) // 2:
            return 0.0
        return float(edges[row[inside], col[inside]].mean())

    base = score(0.0, 0.0)
    best = (base, 0.0, 0.0)
    steps = round(LEAN_MAX / COARSE_STEP)
    for i in range(-steps, steps + 1):
        for j in range(-steps, steps + 1):
            value = score(i * COARSE_STEP, j * COARSE_STEP)
            if value > best[0]:
                best = (value, i * COARSE_STEP, j * COARSE_STEP)
    _, ke0, kn0 = best
    fine = round(COARSE_STEP / FINE_STEP)
    for i in range(-fine, fine + 1):
        for j in range(-fine, fine + 1):
            ke, kn = ke0 + i * FINE_STEP, kn0 + j * FINE_STEP
            value = score(ke, kn)
            if value > best[0]:
                best = (value, ke, kn)
    value, ke, kn = best
    gain = value / base if base > 0 else 1.0
    if gain < MIN_GAIN:
        return Lean(0.0, 0.0, round(gain, 3), len(samples), False)
    return Lean(round(ke, 3), round(kn, 3), round(gain, 3), len(samples), True)


@dataclass(frozen=True)
class RoofCrop:
    jpeg: bytes
    bbox: tuple[float, float, float, float]  # projected, exact pixel edges

    def uv(self, e: float, n: float) -> tuple[float, float]:
        min_e, min_n, max_e, max_n = self.bbox
        return ((e - min_e) / (max_e - min_e), (max_n - n) / (max_n - min_n))


def roof_crop(photo: Photo, points: list[tuple[float, float, float]], lean: Lean) -> RoofCrop | None:
    """Crop of the photograph under the shifted roof points (e, n, height above ground)."""
    shifted = [(e + lean.ke * h, n + lean.kn * h) for e, n, h in points]
    min_e = min(p[0] for p in shifted) - ROOF_MARGIN_M
    max_e = max(p[0] for p in shifted) + ROOF_MARGIN_M
    min_n = min(p[1] for p in shifted) - ROOF_MARGIN_M
    max_n = max(p[1] for p in shifted) + ROOF_MARGIN_M
    left = max(0, math.floor((min_e - photo.bbox[0]) / photo.res_e))
    right = min(photo.width, math.ceil((max_e - photo.bbox[0]) / photo.res_e))
    top = max(0, math.floor((photo.bbox[3] - max_n) / photo.res_n))
    bottom = min(photo.height, math.ceil((photo.bbox[3] - min_n) / photo.res_n))
    if right - left < 2 or bottom - top < 2:
        return None  # the roof is outside the photograph
    crop = photo.image.crop((left, top, right, bottom))
    if max(crop.size) > ROOF_PX_MAX:
        scale = ROOF_PX_MAX / max(crop.size)
        crop = crop.resize((max(2, round(crop.size[0] * scale)), max(2, round(crop.size[1] * scale))),
                           Image.Resampling.LANCZOS)
    out = io.BytesIO()
    crop.save(out, format="JPEG", quality=JPEG_QUALITY)
    bbox = (photo.bbox[0] + left * photo.res_e, photo.bbox[3] - bottom * photo.res_n,
            photo.bbox[0] + right * photo.res_e, photo.bbox[3] - top * photo.res_n)
    return RoofCrop(out.getvalue(), bbox)
