"""Geocoding adapter: IGN Géoplateforme (Base Adresse Nationale), France only.

Returns candidates; never picks one for the user. `ambiguous` tells the UI it
must insist on an explicit choice (several close candidates, or a vague match).
The raw query is neither logged nor stored here.
"""

import logging
import math
import re

from shapely.geometry import shape
from shapely.ops import linemerge, unary_union

from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.geo import aoi, fetch
from app.domain.worldfactory.geo.sources import SOURCES

log = logging.getLogger("wf.geo")

SOURCE_ID = "ign-geocodage"
PATH = "/geocodage/search"
MAX_QUERY = 200
# Precision of the returned point, by BAN result type.
PRECISION = {
    "housenumber": ("adresse", "Numéro dans la voie : point à quelques mètres près"),
    "street": ("voie", "Centre approximatif de la voie : vérifier le point"),
    "locality": ("lieu-dit", "Lieu-dit : point indicatif"),
    "municipality": ("commune", "Commune entière : point trop vague pour un quartier"),
}
VAGUE = {"locality", "municipality"}
# A BAN "street" point lies somewhere on the roadway: for a square, the
# centre of its BD TOPO geometry (named way, same BAN identifier) is better.
SQUARE_WORDS = {"place", "placette", "parvis", "esplanade", "rond-point", "square", "carrefour"}
SQUARE_SOURCE_ID = "ign-bdtopo"
SQUARE_LAYER = "BDTOPO_V3:voie_nommee"
SQUARE_SEARCH_M = 300.0  # half side of the search box around the BAN point
SQUARE_MARGIN_M = 50.0  # around the square: the surrounding roadway and first facades
ROUNDABOUT_LAYER = "BDTOPO_V3:troncon_de_route"
ROUNDABOUT_TOUCH_M = 5.0  # a ring belongs to the square when it touches its geometry
MAX_REFINED = 2
CLOSE_SCORE = 0.05
LOW_SCORE = 0.6


class GeocodeError(ValueError):
    """Invalid query (empty, too long)."""


def normalize(query: str) -> str:
    text = re.sub(r"\s+", " ", query or "").strip()
    if len(text) < 3:
        raise GeocodeError("adresse trop courte (3 caractères minimum)")
    if len(text) > MAX_QUERY:
        raise GeocodeError(f"adresse trop longue ({MAX_QUERY} caractères maximum)")
    return text


def candidate(feature: dict) -> dict | None:
    props = feature.get("properties") or {}
    geometry = feature.get("geometry") or {}
    coords = geometry.get("coordinates") or []
    if geometry.get("type") != "Point" or len(coords) < 2:
        return None
    lon, lat = float(coords[0]), float(coords[1])
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        return None
    kind = props.get("type") or "unknown"
    precision, precision_note = PRECISION.get(kind, ("inconnue", "Précision non communiquée"))
    return {
        "label": str(props.get("label") or props.get("name") or "")[:200],
        "score": round(float(props.get("score") or 0.0), 4),
        "type": kind,
        "precision": precision,
        "precision_note": precision_note,
        "city": props.get("city"),
        "postcode": props.get("postcode"),
        "citycode": props.get("citycode"),
        "context": props.get("context"),
        "location": {"longitude": round(lon, 7), "latitude": round(lat, 7),
                     "source_id": SOURCE_ID},
        "source_feature_id": str(props.get("banId") or props.get("id") or "") or None,
        "ban_street_id": str(props.get("id") or "") or None if kind == "street" else None,
    }


def is_square(c: dict) -> bool:
    first = (c["label"].split(" ", 1)[0] if c["label"] else "").lower()
    return c["type"] == "street" and bool(c.get("ban_street_id")) and first in SQUARE_WORDS


def suggested_radius(width_m: float, height_m: float) -> float:
    """Enough to hold the square and its facades, within the allowed radius."""
    settings = get_wf_settings()
    wanted = max(width_m, height_m) / 2 + SQUARE_MARGIN_M
    return float(min(settings.geo_max_radius_m, max(30, 5 * math.ceil(wanted / 5))))


def _wfs_params(layer: str, **extra) -> dict:
    return {"SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
            "TYPENAMES": layer, "SRSNAME": aoi.PROJECTED, "COUNT": 500,
            "OUTPUTFORMAT": "application/json", **extra}


async def _roundabouts(geometry, box: tuple[float, float, float, float]):
    """Roundabout rings (BD TOPO nature 'Rond-point') touching the square's geometry.

    A ring is often named only in part (the Étoile: the 16th arrondissement
    section), so the whole connected ring is what gives the true centre."""
    min_e, min_n, max_e, max_n = box
    try:
        data, _ = await fetch.get_json(SQUARE_SOURCE_ID, "/wfs/ows", _wfs_params(
            ROUNDABOUT_LAYER, CQL_FILTER=(
                f"nature='Rond-point' AND BBOX(geometrie,{min_e:.2f},{min_n:.2f},"
                f"{max_e:.2f},{max_n:.2f},'EPSG:2154')")))
        lines = [shape(f["geometry"]) for f in data.get("features") or [] if f.get("geometry")]
    except (fetch.GeoUnavailable, ValueError, KeyError, TypeError):
        return []
    if not lines:
        return []
    merged = linemerge(unary_union(lines))
    rings = list(getattr(merged, "geoms", [merged]))
    return [r for r in rings if r.distance(geometry) <= ROUNDABOUT_TOUCH_M]


async def refine_square(c: dict) -> dict:
    """Move a square's point to the centre of its BD TOPO geometry; unchanged on failure."""
    e, n = aoi.to_projected(c["location"]["longitude"], c["location"]["latitude"])
    half = SQUARE_SEARCH_M
    try:
        data, _ = await fetch.get_json(SQUARE_SOURCE_ID, "/wfs/ows", _wfs_params(
            SQUARE_LAYER, BBOX=f"{e - half:.2f},{n - half:.2f},{e + half:.2f},{n + half:.2f}"
                               ",urn:ogc:def:crs:EPSG::2154"))
        geometry = next(shape(f["geometry"]) for f in data.get("features") or []
                        if (f.get("properties") or {}).get("identifiant_voie_ban")
                        == c["ban_street_id"] and f.get("geometry"))
    except (fetch.GeoUnavailable, StopIteration, ValueError, KeyError, TypeError) as exc:
        log.info("geo square: point BAN conservé (%s)", type(exc).__name__)
        return c
    rings = await _roundabouts(geometry, (e - half, n - half, e + half, n + half))
    if rings:
        geometry = unary_union([geometry, *rings])
    min_e, min_n, max_e, max_n = geometry.bounds
    ce, cn = (min_e + max_e) / 2, (min_n + max_n) / 2
    lon, lat = aoi.to_geographic(ce, cn)
    moved = math.hypot(ce - e, cn - n)
    width, height = max_e - min_e, max_n - min_n
    return {**c,
            "precision": "place",
            "precision_note": (f"Centre de la place d'après sa géométrie BD TOPO"
                               + (" et son rond-point" if rings else "")
                               + f" ({width:.0f} × {height:.0f} m) ; le point de l'adresse "
                               f"était à {moved:.0f} m"),
            "location": {"longitude": round(lon, 7), "latitude": round(lat, 7),
                         "source_id": SQUARE_SOURCE_ID},
            "address_location": c["location"],
            "extent_m": [round(width, 1), round(height, 1)],
            "suggested_radius_m": suggested_radius(width, height)}


def is_ambiguous(candidates: list[dict]) -> tuple[bool, list[str]]:
    reasons = []
    if not candidates:
        return True, ["aucun résultat"]
    top = candidates[0]
    if top["score"] < LOW_SCORE:
        reasons.append("correspondance faible")
    if top["type"] in VAGUE:
        reasons.append("résultat trop vague (commune ou lieu-dit)")
    close = [c for c in candidates[1:]
             if top["score"] - c["score"] <= CLOSE_SCORE and c["label"] != top["label"]]
    if close:
        reasons.append(f"{len(close) + 1} candidats proches")
    return bool(reasons), reasons


async def search(query: str, limit: int = 5) -> dict:
    text = normalize(query)
    limit = max(1, min(10, int(limit)))
    data, _ = await fetch.get_json(SOURCE_ID, PATH, {
        "q": text, "limit": limit, "index": "address", "autocomplete": 0})
    candidates = [c for c in (candidate(f) for f in data.get("features") or []) if c]
    candidates.sort(key=lambda c: -c["score"])
    squares = [i for i, c in enumerate(candidates) if is_square(c)][:MAX_REFINED]
    for i in squares:
        candidates[i] = await refine_square(candidates[i])
    ambiguous, reasons = is_ambiguous(candidates)
    return {
        "candidates": candidates,
        "ambiguous": ambiguous,
        "ambiguity_reasons": reasons,
        "must_choose": True,  # the point is never chosen for the user
        "source": SOURCES[SOURCE_ID].wire(),
        "attribution": SOURCES[SOURCE_ID].attribution(None),
    }
