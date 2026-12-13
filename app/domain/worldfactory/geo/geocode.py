"""Geocoding adapter: IGN Géoplateforme (Base Adresse Nationale), France only.

Returns candidates; never picks one for the user. `ambiguous` tells the UI it
must insist on an explicit choice (several close candidates, or a vague match).
The raw query is neither logged nor stored here.
"""

import re

from app.domain.worldfactory.geo import fetch
from app.domain.worldfactory.geo.sources import SOURCES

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
    }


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
    ambiguous, reasons = is_ambiguous(candidates)
    return {
        "candidates": candidates,
        "ambiguous": ambiguous,
        "ambiguity_reasons": reasons,
        "must_choose": True,  # the point is never chosen for the user
        "source": SOURCES[SOURCE_ID].wire(),
        "attribution": SOURCES[SOURCE_ID].attribution(None),
    }
