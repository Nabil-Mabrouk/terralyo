"""Area of interest (AOI) and local frame for a real place.

Metropolitan France only (Corsica included): Lambert-93, EPSG:2154, projected
in metres on RGF93, which IGN services serve natively. Local frame, as in
docs/world-factory/docs/04-geospatial.md:
    X = E - E0 (east), Z = -(N - N0) (north is -Z), Y = H - H0 (up)
with (E0, N0) the chosen point and H0 the ground altitude there (set at
ingestion, from the DEM). WGS84 is always lon, lat in the API.
"""

import math
from functools import lru_cache

from pyproj import CRS, Transformer

from app.domain.worldfactory.config import get_wf_settings

PROJECTED = "EPSG:2154"
GEOGRAPHIC = "EPSG:4326"


class OutsideCoverage(ValueError):
    """The point is outside the area where this pipeline is valid."""


@lru_cache
def _forward() -> Transformer:
    return Transformer.from_crs(GEOGRAPHIC, PROJECTED, always_xy=True)


@lru_cache
def _inverse() -> Transformer:
    return Transformer.from_crs(PROJECTED, GEOGRAPHIC, always_xy=True)


@lru_cache
def coverage() -> tuple[float, float, float, float]:
    """(west, south, east, north) in degrees: EPSG:2154 area of use."""
    area = CRS(PROJECTED).area_of_use
    return (area.west, area.south, area.east, area.north)


def to_projected(lon: float, lat: float) -> tuple[float, float]:
    e, n = _forward().transform(lon, lat)
    return e, n


def to_geographic(e: float, n: float) -> tuple[float, float]:
    lon, lat = _inverse().transform(e, n)
    return lon, lat


def compute(lon: float, lat: float, radius_m: float) -> dict:
    """AOI square of side 2·(radius + margin) centred on the point, in both CRS."""
    settings = get_wf_settings()
    if not (10.0 <= radius_m <= settings.geo_max_radius_m):
        raise ValueError(f"rayon hors bornes (10 à {settings.geo_max_radius_m:g} m)")
    west, south, east, north = coverage()
    if not (west <= lon <= east and south <= lat <= north):
        raise OutsideCoverage("point hors de la France métropolitaine (Lambert-93) : "
                              "les autres territoires viendront plus tard")
    e0, n0 = to_projected(lon, lat)
    half = radius_m + settings.geo_aoi_margin_m
    bbox = [e0 - half, n0 - half, e0 + half, n0 + half]
    corners = [to_geographic(e, n) for e in (bbox[0], bbox[2]) for n in (bbox[1], bbox[3])]
    # Round-trip check of the projection at the origin (fails loudly on a broken PROJ setup).
    back_lon, back_lat = to_geographic(e0, n0)
    roundtrip_m = math.hypot((back_lon - lon) * 111_320 * math.cos(math.radians(lat)),
                             (back_lat - lat) * 110_540)
    if roundtrip_m > 0.001:
        raise RuntimeError(f"aller-retour de projection incohérent ({roundtrip_m:.4f} m)")
    return {
        "crs": PROJECTED,
        "frame": {"x": "E - E0 (est)", "y": "H - H0 (haut)", "z": "-(N - N0) (nord = -Z)"},
        "origin": {"longitude": round(lon, 7), "latitude": round(lat, 7),
                   "e": round(e0, 3), "n": round(n0, 3), "h": None},
        "radius_m": float(radius_m),
        "margin_m": settings.geo_aoi_margin_m,
        "size_m": round(2 * half, 3),
        "bbox_projected": [round(v, 3) for v in bbox],
        "bbox_wgs84": [round(min(c[0] for c in corners), 7), round(min(c[1] for c in corners), 7),
                       round(max(c[0] for c in corners), 7), round(max(c[1] for c in corners), 7)],
    }


def to_local(aoi: dict, e: float, n: float, h: float | None = None) -> tuple[float, float, float]:
    """Projected (E, N, H) -> local (X, Y, Z) in metres."""
    origin = aoi["origin"]
    h0 = origin["h"] or 0.0
    return (e - origin["e"], (h - h0) if h is not None else 0.0, -(n - origin["n"]))


def from_local(aoi: dict, x: float, z: float) -> tuple[float, float]:
    """Local (X, Z) -> projected (E, N)."""
    origin = aoi["origin"]
    return origin["e"] + x, origin["n"] - z
