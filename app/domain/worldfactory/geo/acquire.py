"""Acquisition of raw source data for an AOI, cached and immutable (D031).

A request descriptor fully determines what is downloaded (source, layer, bbox,
CRS, format, parameters). Its canonical hash, with ACQUIRE_VERSION, is the
cache key: an identical request is reused, never downloaded twice. The raw
data is stored as one JSON blob in the CAS and referenced by the world.
"""

import json
import math
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.worldfactory import protocol
from app.domain.worldfactory.blobs import grant_world_blobs, put_blob, read_blob_bytes
from app.domain.worldfactory.geo import aoi as aoi_mod
from app.domain.worldfactory.geo import fetch
from app.domain.worldfactory.models import Blob, GeoAcquisition

ACQUIRE_VERSION = "1"
WFS_PATH = "/wfs/ows"
ALTI_PATH = "/altimetrie/1.0/calcul/alti/rest/elevation.json"
ALTI_RESOURCE = "ign_rge_alti_wld"
NODATA = -99999.0
WFS_PAGE = 500
# Beyond this, the AOI is too dense for the MVP: refuse instead of truncating silently.
MAX_FEATURES = 3000
# Relief grid: at most 70 × 70 samples, never finer than 2 m (RGE ALTI is 1 m to 5 m).
GRID_MIN_SPACING_M = 2.0
GRID_MAX_SIDE = 70
# Points per altimetry GET (URL length; the service refuses ~10 kB URLs with 414).
ALTI_CHUNK = 250
# Aerial photograph (BD ORTHO): 20 cm per pixel, at most 2048 px per side.
WMS_PATH = "/wms-r/wms"
ORTHO_LAYER = "HR.ORTHOIMAGERY.ORTHOPHOTOS"
ORTHO_PIXEL_M = 0.2
ORTHO_MAX_PX = 2048
ORTHO_MAX_BYTES = 8 * 1024 * 1024
JSON = "application/json"
JPEG = "image/jpeg"
BIL = "image/x-bil"
# Canopy heights (LiDAR HD MNH): 50 cm per pixel, at most 1024 px per side.
CANOPY_LAYER = "IGNF_LIDAR-HD_MNH_ELEVATION.ELEVATIONGRIDCOVERAGE.LAMB93"
CANOPY_PIXEL_M = 0.5
CANOPY_MAX_PX = 1024

LAYERS = {
    "buildings": ("ign-bdtopo", "BDTOPO_V3:batiment"),
    "roads": ("ign-bdtopo", "BDTOPO_V3:troncon_de_route"),
}


class AcquisitionError(Exception):
    """The data cannot be used (too dense, malformed): not retried."""


@dataclass
class Acquired:
    record: GeoAcquisition
    data: dict
    reused: bool


def wfs_descriptor(area: dict, layer: str) -> dict:
    source_id, typename = LAYERS[layer]
    bbox = area["bbox_projected"]
    return {"source_id": source_id, "dataset": typename, "kind": "wfs", "layer": layer,
            "path": WFS_PATH, "crs": aoi_mod.PROJECTED,
            "bbox": [round(v, 2) for v in bbox], "format": "application/json"}


def relief_grid(area: dict) -> dict:
    """Regular grid in the projected CRS covering the AOI bbox (edges included)."""
    min_e, min_n, max_e, max_n = area["bbox_projected"]
    side = max_e - min_e
    cells = max(1, min(GRID_MAX_SIDE - 1, math.floor(side / GRID_MIN_SPACING_M)))
    spacing = side / cells
    return {"min_e": round(min_e, 3), "min_n": round(min_n, 3), "spacing_m": round(spacing, 4),
            "cols": cells + 1, "rows": cells + 1}


def relief_descriptor(area: dict) -> dict:
    return {"source_id": "ign-rgealti", "dataset": ALTI_RESOURCE, "kind": "elevation-grid",
            "path": ALTI_PATH, "crs": aoi_mod.PROJECTED, "grid": relief_grid(area),
            "format": "application/json"}


def ortho_descriptor(area: dict) -> dict:
    bbox = area["bbox_projected"]
    side = bbox[2] - bbox[0]
    pixels = max(64, min(ORTHO_MAX_PX, math.ceil(side / ORTHO_PIXEL_M)))
    return {"source_id": "ign-bdortho", "dataset": ORTHO_LAYER, "kind": "image", "layer": "ortho",
            "path": WMS_PATH, "crs": aoi_mod.PROJECTED, "bbox": [round(v, 2) for v in bbox],
            "width": pixels, "height": pixels, "format": JPEG}


def canopy_descriptor(area: dict) -> dict:
    bbox = area["bbox_projected"]
    side = bbox[2] - bbox[0]
    pixels = max(32, min(CANOPY_MAX_PX, math.ceil(side / CANOPY_PIXEL_M)))
    return {"source_id": "ign-lidarhd", "dataset": CANOPY_LAYER, "kind": "raster",
            "layer": "canopy", "path": WMS_PATH, "crs": aoi_mod.PROJECTED,
            "bbox": [round(v, 2) for v in bbox], "width": pixels, "height": pixels,
            "format": "image/x-bil;bits=32"}


def cache_key(descriptor: dict) -> str:
    return protocol.canonical_hash({"descriptor": descriptor, "acquire_version": ACQUIRE_VERSION})


def grid_points(grid: dict) -> list[tuple[float, float]]:
    """Projected (E, N) of every sample, row-major from the south-west corner."""
    return [(grid["min_e"] + c * grid["spacing_m"], grid["min_n"] + r * grid["spacing_m"])
            for r in range(grid["rows"]) for c in range(grid["cols"])]


async def _download_wfs(descriptor: dict) -> tuple[dict, str | None]:
    bbox = descriptor["bbox"]
    features: list[dict] = []
    matched = None
    start = 0
    while True:
        page, _ = await fetch.get_json(descriptor["source_id"], descriptor["path"], {
            "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
            "TYPENAMES": descriptor["dataset"], "SRSNAME": descriptor["crs"],
            "BBOX": ",".join(f"{v:.2f}" for v in bbox) + ",urn:ogc:def:crs:EPSG::2154",
            "OUTPUTFORMAT": descriptor["format"], "COUNT": WFS_PAGE, "STARTINDEX": start,
            "SORTBY": "cleabs"})
        batch = page.get("features")
        if not isinstance(batch, list):
            raise AcquisitionError("réponse WFS sans liste d'objets")
        matched = page.get("numberMatched", matched)
        if isinstance(matched, int) and matched > MAX_FEATURES:
            raise AcquisitionError(f"zone trop dense : {matched} objets "
                                   f"({descriptor['layer']}, maximum {MAX_FEATURES})")
        features.extend(batch)
        start += len(batch)
        if len(batch) < WFS_PAGE or (isinstance(matched, int) and start >= matched):
            break
        if start > MAX_FEATURES:
            raise AcquisitionError("pagination WFS sans fin")
    updated = max((str(f.get("properties", {}).get("date_modification") or "")[:10]
                   for f in features), default="") or None
    return ({"type": "FeatureCollection", "crs": descriptor["crs"], "features": features,
             "number_matched": matched}, updated)


async def _download_relief(descriptor: dict) -> tuple[dict, str | None]:
    points = grid_points(descriptor["grid"])
    lonlat = [aoi_mod.to_geographic(e, n) for e, n in points]
    elevations: list[float] = []
    for i in range(0, len(lonlat), ALTI_CHUNK):
        chunk = lonlat[i:i + ALTI_CHUNK]
        data, _ = await fetch.get_json(descriptor["source_id"], descriptor["path"], {
            "lon": "|".join(f"{lon:.7f}" for lon, _ in chunk),
            "lat": "|".join(f"{lat:.7f}" for _, lat in chunk),
            "resource": descriptor["dataset"], "zonly": "true", "delimiter": "|"})
        values = data.get("elevations")
        if not isinstance(values, list) or len(values) != len(chunk):
            raise AcquisitionError("réponse altimétrique incomplète")
        elevations.extend(float(v) for v in values)
    return ({"grid": descriptor["grid"], "crs": descriptor["crs"], "nodata": NODATA,
             "elevations": elevations}, None)


async def _download_raster(descriptor: dict) -> bytes:
    """WMS GetMap of float32 values; only a body of exactly width × height × 4 bytes is kept."""
    expected = descriptor["width"] * descriptor["height"] * 4
    body, headers = await fetch.get_bytes(descriptor["source_id"], descriptor["path"], {
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap",
        "LAYERS": descriptor["dataset"], "STYLES": "", "CRS": descriptor["crs"],
        "BBOX": ",".join(f"{v:.2f}" for v in descriptor["bbox"]),
        "WIDTH": descriptor["width"], "HEIGHT": descriptor["height"],
        "FORMAT": descriptor["format"]}, max_bytes=expected + 1024)
    if len(body) != expected:
        kind = headers.get("content-type", "inconnu")
        raise AcquisitionError(f"raster de hauteurs invalide (réponse {kind}, {len(body)} o)")
    return body


async def _download_image(descriptor: dict) -> bytes:
    """WMS GetMap. An error comes back as XML with HTTP 200: only a JPEG is accepted."""
    body, headers = await fetch.get_bytes(descriptor["source_id"], descriptor["path"], {
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap",
        "LAYERS": descriptor["dataset"], "STYLES": "", "CRS": descriptor["crs"],
        "BBOX": ",".join(f"{v:.2f}" for v in descriptor["bbox"]),
        "WIDTH": descriptor["width"], "HEIGHT": descriptor["height"],
        "FORMAT": descriptor["format"]}, max_bytes=ORTHO_MAX_BYTES)
    if not (body[:3] == b"\xff\xd8\xff" and body.rstrip(b"\x00")[-2:] == b"\xff\xd9"):
        kind = headers.get("content-type", "inconnu")
        raise AcquisitionError(f"image aérienne invalide (réponse {kind})")
    return body


def _decode(raw: bytes, media_type: str):
    return raw if media_type != JSON else json.loads(raw)


async def acquire(db: AsyncSession, tenant_id: str, world_id: str, descriptor: dict) -> Acquired:
    """Return the cached acquisition for this descriptor, or download and store it."""
    key = cache_key(descriptor)
    existing = (await db.execute(select(GeoAcquisition).where(
        GeoAcquisition.tenant_id == tenant_id, GeoAcquisition.cache_key == key))
    ).scalar_one_or_none()
    if existing is not None:
        blob = await db.get(Blob, existing.sha256)
        data = _decode(await read_blob_bytes(db, blob), existing.media_type)
        await grant_world_blobs(db, tenant_id, world_id, {existing.sha256})
        await db.commit()
        return Acquired(existing, data, reused=True)

    media_type = JSON
    if descriptor["kind"] == "wfs":
        data, updated = await _download_wfs(descriptor)
        count = len(data["features"])
    elif descriptor["kind"] == "elevation-grid":
        data, updated = await _download_relief(descriptor)
        count = len(data["elevations"])
    elif descriptor["kind"] == "image":
        data, updated, count, media_type = await _download_image(descriptor), None, 1, JPEG
    elif descriptor["kind"] == "raster":
        data, updated, media_type = await _download_raster(descriptor), None, BIL
        count = descriptor["width"] * descriptor["height"]
    else:
        raise AcquisitionError(f"type d'acquisition inconnu : {descriptor['kind']}")
    raw = data if media_type != JSON else \
        json.dumps(data, separators=(",", ":"), sort_keys=True).encode()
    stored = await put_blob(db, raw, media_type)
    record = GeoAcquisition(
        tenant_id=tenant_id, world_id=world_id, source_id=descriptor["source_id"],
        dataset=descriptor["dataset"], request=descriptor, cache_key=key,
        sha256=stored["sha256"], media_type=media_type, size_bytes=len(raw),
        feature_count=count, source_updated=updated, status="complete")
    db.add(record)
    await grant_world_blobs(db, tenant_id, world_id, {stored["sha256"]})
    try:
        await db.commit()
    except IntegrityError:  # same request stored concurrently: use that one
        await db.rollback()
        return await acquire(db, tenant_id, world_id, descriptor)
    return Acquired(record, data, reused=False)


async def load(db: AsyncSession, tenant_id: str, acquisition_id: str):
    """(record, data): a dict for JSON acquisitions, the raw bytes for an image."""
    record = (await db.execute(select(GeoAcquisition).where(
        GeoAcquisition.id == acquisition_id, GeoAcquisition.tenant_id == tenant_id))
    ).scalar_one()
    blob = await db.get(Blob, record.sha256)
    return record, _decode(await read_blob_bytes(db, blob), record.media_type)


def acquisition_wire(record: GeoAcquisition) -> dict:
    return {"acquisition_id": record.id, "source_id": record.source_id,
            "dataset": record.dataset, "sha256": record.sha256, "size_bytes": record.size_bytes,
            "feature_count": record.feature_count, "source_updated": record.source_updated,
            "acquired_at": record.acquired_at.isoformat() if record.acquired_at else None,
            "status": record.status}
