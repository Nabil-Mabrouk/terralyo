"""M6 — address to world (D030: geocoding, AOI, outbound HTTP policy).

No network: the geo HTTP client runs on an httpx.MockTransport whose
responses copy the format of the IGN Géoplateforme services.
"""

import json

import httpx
import pytest

from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.geo import aoi, fetch, geocode
from app.domain.worldfactory.geo.limits import geocode_limiter
from tests.domain.conftest import make_user

pytestmark = pytest.mark.anyio

# Place du Capitole, Toulouse: BAN gives its own Lambert-93 x/y with the point.
CAPITOLE = {"lon": 1.443054, "lat": 43.604354, "e": 574264.53, "n": 6279606.35}


def ban_feature(label, score, kind, lon, lat, fid="31555_1676"):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {"label": label, "score": score, "id": fid, "type": kind,
                           "name": label.split(" 3")[0], "postcode": "31000",
                           "citycode": "31555", "city": "Toulouse",
                           "context": "31, Haute-Garonne, Occitanie", "_type": "address"}}


class FakeGeo:
    """Programmable Géoplateforme: a queue of responses per path, and the requests seen."""

    def __init__(self):
        self.responses: dict[str, list[httpx.Response]] = {}
        self.requests: list[httpx.Request] = []

    def queue(self, path: str, *responses: httpx.Response) -> None:
        self.responses.setdefault(path, []).extend(responses)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        queue = self.responses.get(request.url.path) or []
        if not queue:
            return httpx.Response(404, json={"error": "not mocked"})
        return queue.pop(0) if len(queue) > 1 else queue[0]


@pytest.fixture
def geo(monkeypatch):
    fake = FakeGeo()
    monkeypatch.setattr(fetch, "transport", httpx.MockTransport(fake.handler))
    monkeypatch.setattr(fetch, "check_dns", False)
    monkeypatch.setattr(fetch, "MAX_RETRY_AFTER_S", 0.01)
    geocode_limiter.reset()
    yield fake
    geocode_limiter.reset()


def collection(*features):
    return httpx.Response(200, json={"type": "FeatureCollection", "features": list(features)})


# ------------------------------------------------------------------ geocoding

async def test_geocode_returns_candidates_with_source_and_never_chooses(client, geo):
    _, headers = await make_user("geo@example.com")
    geo.queue("/geocodage/search", collection(
        ban_feature("12 Place du Capitole 31000 Toulouse", 0.97, "housenumber",
                    CAPITOLE["lon"], CAPITOLE["lat"], fid="31555_1676_00012")))
    response = await client.post("/api/wf/v1/geocode", json={"q": "12 place du capitole"},
                                 headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["must_choose"] is True
    assert body["ambiguous"] is False
    [best] = body["candidates"]
    assert best["precision"] == "adresse"
    assert best["covered"] is True
    assert best["location"] == {"longitude": CAPITOLE["lon"], "latitude": CAPITOLE["lat"],
                                "source_id": "ign-geocodage"}
    assert body["source"]["license_ref"] == "etalab-2.0"
    assert body["attribution"].startswith("IGN")
    # Search on submit, never autocomplete; query sent once, to the allowlisted host.
    [request] = geo.requests
    assert request.url.host == "data.geopf.fr" and request.url.scheme == "https"
    assert request.url.params["autocomplete"] == "0"


def voie_nommee(ban_id, e, n, width, height):
    """A BD TOPO named way: the outline of a rectangular square, Lambert-93."""
    x0, y0, x1, y1 = e - width / 2, n - height / 2, e + width / 2, n + height / 2
    return {"type": "Feature", "properties": {"identifiant_voie_ban": ban_id,
                                              "nom_voie_ban": "Place du Capitole"},
            "geometry": {"type": "MultiLineString", "coordinates": [
                [[x0, y0], [x1, y0], [x1, y1]], [[x1, y1], [x0, y1], [x0, y0]]]}}


async def test_geocode_recentres_a_square_on_its_bd_topo_geometry(client, geo):
    _, headers = await make_user("geo@example.com")
    # The BAN "street" point lies on the roadway, 40 m west and 20 m south of the centre.
    geo.queue("/geocodage/search", collection(
        ban_feature("Place du Capitole 31000 Toulouse", 0.96, "street",
                    CAPITOLE["lon"], CAPITOLE["lat"])))
    geo.queue("/wfs/ows", collection(
        voie_nommee("31555_9999", CAPITOLE["e"], CAPITOLE["n"], 10, 10),  # another way
        voie_nommee("31555_1676", CAPITOLE["e"] + 40, CAPITOLE["n"] + 20, 80, 120)),
        collection())  # no roundabout
    response = await client.post("/api/wf/v1/geocode", json={"q": "place du capitole"},
                                 headers=headers)
    assert response.status_code == 200, response.text
    [best] = response.json()["candidates"]
    assert best["precision"] == "place" and best["location"]["source_id"] == "ign-bdtopo"
    e, n = aoi.to_projected(best["location"]["longitude"], best["location"]["latitude"])
    assert abs(e - (CAPITOLE["e"] + 40)) < 0.05 and abs(n - (CAPITOLE["n"] + 20)) < 0.05
    assert best["extent_m"] == [80.0, 120.0]
    assert best["suggested_radius_m"] == 110.0  # 120 / 2 + 50 m of roadway and facades
    assert "était à 45 m" in best["precision_note"]
    assert best["address_location"]["source_id"] == "ign-geocodage"
    wfs = geo.requests[1]
    assert wfs.url.params["TYPENAMES"] == "BDTOPO_V3:voie_nommee"
    ring_query = geo.requests[2].url.params
    assert ring_query["TYPENAMES"] == "BDTOPO_V3:troncon_de_route"
    assert ring_query["CQL_FILTER"].startswith("nature='Rond-point' AND BBOX(geometrie,")
    # The recentred point is accepted to build the place.
    created = await client.post("/api/wf/v1/worlds", headers={
        **headers, "Idempotency-Key": str(uuid.uuid4())}, json={
        "mode": "address", "radius_m": best["suggested_radius_m"], "name": best["label"],
        "location": best["location"],
        "budget": {"mode": "LOCAL_ONLY", "currency": "USD", "maximum": "0"}})
    assert created.status_code == 202, created.text
    assert created.json()["aoi"]["size_m"] == 240.0


async def test_geocode_centres_a_round_square_on_its_whole_ring(client, geo):
    """The Étoile case: only one arrondissement's part of the ring is named."""
    _, headers = await make_user("geo@example.com")
    geo.queue("/geocodage/search", collection(
        ban_feature("Place du Capitole 31000 Toulouse", 0.96, "street",
                    CAPITOLE["lon"], CAPITOLE["lat"])))
    e, n, r = CAPITOLE["e"] + 60, CAPITOLE["n"] + 60, 65.0  # true centre, ring radius
    import math as _m
    ring = [[e + r * _m.cos(a / 16 * _m.pi), n + r * _m.sin(a / 16 * _m.pi)] for a in range(33)]
    quarter = ring[16:25]  # the named part: south-west quarter of the ring
    named = {"type": "Feature", "properties": {"identifiant_voie_ban": "31555_1676"},
             "geometry": {"type": "MultiLineString", "coordinates": [quarter]}}
    sections = [{"type": "Feature", "properties": {"nature": "Rond-point"},
                 "geometry": {"type": "LineString", "coordinates": ring[i:i + 9]}}
                for i in range(0, 32, 8)]
    far = {"type": "Feature", "properties": {"nature": "Rond-point"},
           "geometry": {"type": "LineString", "coordinates": [[e + 250, n], [e + 260, n]]}}
    geo.queue("/wfs/ows", collection(named), collection(*sections, far))
    response = await client.post("/api/wf/v1/geocode", json={"q": "place"}, headers=headers)
    [best] = response.json()["candidates"]
    ce, cn = aoi.to_projected(best["location"]["longitude"], best["location"]["latitude"])
    assert abs(ce - e) < 0.5 and abs(cn - n) < 0.5  # the ring's centre, not the quarter's
    assert best["extent_m"] == [130.0, 130.0]  # the far roundabout is not part of it
    assert "et son rond-point" in best["precision_note"]
    assert best["suggested_radius_m"] == 115.0


async def test_geocode_keeps_the_address_point_when_the_square_is_not_found(client, geo):
    _, headers = await make_user("geo@example.com")
    geo.queue("/geocodage/search", collection(
        ban_feature("Place du Capitole 31000 Toulouse", 0.96, "street",
                    CAPITOLE["lon"], CAPITOLE["lat"])))
    # No /wfs/ows answer mocked: 404, the BAN point stays, flagged to be checked.
    response = await client.post("/api/wf/v1/geocode", json={"q": "place du capitole"},
                                 headers=headers)
    [best] = response.json()["candidates"]
    assert best["precision"] == "voie" and "vérifier le point" in best["precision_note"]
    assert best["location"]["source_id"] == "ign-geocodage"
    assert "suggested_radius_m" not in best
    # Ordinary streets are never recentred.
    assert not geocode.is_square({"label": "Rue de Metz", "type": "street",
                                  "ban_street_id": "31555_1"})


async def test_geocode_flags_ambiguity(client, geo):
    _, headers = await make_user("geo@example.com")
    geo.queue("/geocodage/search", collection(
        ban_feature("Rue de la Paix 50100 Cherbourg-en-Cotentin", 0.98, "street", -1.62, 49.64),
        ban_feature("Rue de la Paix 33200 Bordeaux", 0.979, "street", -0.60, 44.85),
        ban_feature("Rue de la Paix 44000 Nantes", 0.976, "street", -1.55, 47.21)))
    body = (await client.post("/api/wf/v1/geocode", json={"q": "rue de la paix"},
                              headers=headers)).json()
    assert body["ambiguous"] is True
    assert "3 candidats proches" in body["ambiguity_reasons"]
    assert [c["score"] for c in body["candidates"]] == sorted(
        (c["score"] for c in body["candidates"]), reverse=True)
    assert all(c["precision"] == "voie" for c in body["candidates"])


async def test_geocode_vague_and_outside_coverage(client, geo):
    _, headers = await make_user("geo@example.com")
    geo.queue("/geocodage/search", collection(
        ban_feature("Toulouse", 0.95, "municipality", 1.44, 43.60),
        ban_feature("Rue Victor Hugo 97110 Pointe-à-Pitre", 0.70, "street", -61.53, 16.24)))
    body = (await client.post("/api/wf/v1/geocode", json={"q": "toulouse"},
                              headers=headers)).json()
    assert body["ambiguous"] is True
    assert any("vague" in r for r in body["ambiguity_reasons"])
    assert [c["covered"] for c in body["candidates"]] == [True, False]


async def test_geocode_rejects_bad_queries_without_calling(client, geo):
    _, headers = await make_user("geo@example.com")
    for payload in ({"q": "ab"}, {"q": "x" * 201}, {"q": 12}, {"q": "rue", "limit": "5"}):
        response = await client.post("/api/wf/v1/geocode", json=payload, headers=headers)
        assert response.status_code == 422, payload
    assert geo.requests == []


async def test_geocode_unavailable_is_explicit(client, geo, monkeypatch):
    _, headers = await make_user("geo@example.com")
    geo.queue("/geocodage/search", httpx.Response(503), httpx.Response(503), httpx.Response(503))
    response = await client.post("/api/wf/v1/geocode", json={"q": "place du capitole"},
                                 headers=headers)
    assert response.status_code == 503
    assert response.json()["code"] == "geo_unavailable"
    assert response.json()["details"]["fallback"] == "point saisi à la main"
    assert len(geo.requests) == fetch.MAX_RETRIES + 1  # bounded retries
    # The address never appears in the error.
    assert "capitole" not in response.text.lower()

    monkeypatch.setenv("WF_GEO_NETWORK", "false")
    get_wf_settings.cache_clear()
    try:
        response = await client.post("/api/wf/v1/geocode", json={"q": "place du capitole"},
                                     headers=headers)
        assert response.status_code == 503
        assert response.json()["details"]["retryable"] is False
    finally:
        get_wf_settings.cache_clear()
    assert len(geo.requests) == fetch.MAX_RETRIES + 1  # no call with the network off


async def test_geocode_rate_limited_per_tenant(client, geo):
    _, headers = await make_user("geo@example.com")
    geo.queue("/geocodage/search", collection())
    for _ in range(geocode_limiter.max_calls):
        assert (await client.post("/api/wf/v1/geocode", json={"q": "nulle part"},
                                  headers=headers)).status_code == 200
    response = await client.post("/api/wf/v1/geocode", json={"q": "nulle part"}, headers=headers)
    assert response.status_code == 429 and response.json()["code"] == "rate_limited"


async def test_geocode_requires_auth(client, geo):
    response = await client.post("/api/wf/v1/geocode", json={"q": "place du capitole"})
    assert response.status_code == 401
    assert geo.requests == []


# ------------------------------------------------------------ outbound policy

async def test_fetch_retries_429_then_succeeds(geo):
    geo.queue("/geocodage/search", httpx.Response(429, headers={"retry-after": "0"}),
              collection())
    data, _ = await fetch.get_json("ign-geocodage", "/geocodage/search", {"q": "x"})
    assert data["features"] == []
    assert len(geo.requests) == 2


async def test_fetch_refuses_redirects_oversize_and_unknown_sources(geo):
    geo.queue("/geocodage/search", httpx.Response(302, headers={"location": "http://10.0.0.1/"}))
    with pytest.raises(fetch.GeoUnavailable, match="redirection"):
        await fetch.get_json("ign-geocodage", "/geocodage/search", {})
    assert len(geo.requests) == 1  # the redirect target is never requested

    geo.queue("/wfs/ows", httpx.Response(200, content=b"x" * 2048))
    with pytest.raises(fetch.GeoUnavailable, match="trop volumineuse|>"):
        await fetch.get_bytes("ign-bdtopo", "/wfs/ows", {}, max_bytes=1024)

    with pytest.raises(fetch.GeoRefused):
        await fetch.get_json("evil-source", "/x", {})
    for path in ("//evil.example/x", "/a/../b", "relative"):
        with pytest.raises(fetch.GeoRefused):
            await fetch.get_json("ign-bdtopo", path, {})


async def test_dns_guard_rejects_private_addresses(monkeypatch):
    for address in ("127.0.0.1", "10.1.2.3", "192.168.0.10", "169.254.169.254", "::1",
                    "fd00::1", "100.64.0.1"):
        assert fetch._is_public(address) is False, address
    assert fetch._is_public("51.15.0.1") is True

    async def fake_getaddrinfo(host, port, **kwargs):
        return [(None, None, None, None, ("169.254.169.254", 443))]

    import asyncio
    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(fetch.GeoRefused):
        await fetch._assert_public_host("data.geopf.fr")


# ----------------------------------------------------------------------- AOI

def test_projection_matches_the_providers_lambert93():
    e, n = aoi.to_projected(CAPITOLE["lon"], CAPITOLE["lat"])
    # BAN publishes x/y rounded to the centimetre.
    assert abs(e - CAPITOLE["e"]) < 0.02 and abs(n - CAPITOLE["n"]) < 0.02
    lon, lat = aoi.to_geographic(e, n)
    assert abs(lon - CAPITOLE["lon"]) < 1e-9 and abs(lat - CAPITOLE["lat"]) < 1e-9


def test_aoi_frame_bbox_and_north():
    area = aoi.compute(CAPITOLE["lon"], CAPITOLE["lat"], 50)
    assert area["crs"] == "EPSG:2154"
    assert area["size_m"] == 120.0  # 2 × (50 m + 10 m margin)
    e0, n0 = area["origin"]["e"], area["origin"]["n"]
    assert area["bbox_projected"] == [round(e0 - 60, 3), round(n0 - 60, 3),
                                      round(e0 + 60, 3), round(n0 + 60, 3)]
    west, south, east, north = area["bbox_wgs84"]
    assert west < CAPITOLE["lon"] < east and south < CAPITOLE["lat"] < north
    # A point 30 m north and 20 m east of the origin: x = +20, z = -30 (north is -Z).
    x, _, z = aoi.to_local(area, e0 + 20, n0 + 30)
    assert (round(x, 6), round(z, 6)) == (20.0, -30.0)
    assert aoi.from_local(area, x, z) == (e0 + 20, n0 + 30)
    # Lon/lat are never swapped: swapping them leaves France entirely.
    with pytest.raises(aoi.OutsideCoverage):
        aoi.compute(CAPITOLE["lat"], CAPITOLE["lon"], 50)


def test_aoi_bounds_and_coverage():
    for radius in (5, 201, 500):
        with pytest.raises(ValueError):
            aoi.compute(CAPITOLE["lon"], CAPITOLE["lat"], radius)
    with pytest.raises(aoi.OutsideCoverage):
        aoi.compute(-61.53, 16.24, 50)  # Guadeloupe: another projection, later
    corsica = aoi.compute(9.45, 42.70, 30)  # Bastia: Lambert-93 covers Corsica
    assert corsica["size_m"] == 80.0


def test_geocode_query_normalisation():
    assert geocode.normalize("  12   place\tdu  capitole ") == "12 place du capitole"
    with pytest.raises(geocode.GeocodeError):
        geocode.normalize("  a ")
    assert json.dumps(geocode.PRECISION)  # every BAN type has a human precision note


# ===================================================================== D031
# Synthetic, offline geographic fixture (docs/04-geospatial.md "fixture
# géographique synthétique hors réseau"): a 4 % slope with a few no-data
# samples, six buildings covering every height case, roads incl. a tunnel.

import uuid  # noqa: E402

from sqlalchemy import select  # noqa: E402

from app.core.database import SessionLocal  # noqa: E402
from app.domain.worldfactory import protocol  # noqa: E402
from app.domain.worldfactory.generators import gameplay  # noqa: E402
from app.domain.worldfactory.generators.glb import parse_glb  # noqa: E402
from app.domain.worldfactory.geo import acquire, build  # noqa: E402
from app.domain.worldfactory.models import GeoAcquisition, Task  # noqa: E402
from tests.domain.conftest import drain_worker  # noqa: E402

E0, N0 = aoi.to_projected(CAPITOLE["lon"], CAPITOLE["lat"])


def ground(e: float, n: float) -> float:
    return 150.0 + 0.04 * (e - E0) + 0.02 * (n - N0)


def rect(e1, n1, e2, n2, holes=()):
    ring = [[E0 + e1, N0 + n1, 0], [E0 + e2, N0 + n1, 0], [E0 + e2, N0 + n2, 0],
            [E0 + e1, N0 + n2, 0], [E0 + e1, N0 + n1, 0]]
    inner = [[[E0 + a, N0 + b, 0], [E0 + a, N0 + d, 0], [E0 + c, N0 + d, 0], [E0 + c, N0 + b, 0],
              [E0 + a, N0 + b, 0]] for a, b, c, d in holes]
    return {"type": "MultiPolygon", "coordinates": [[ring, *inner]]}


def bati(cleabs, geometry, **props):
    base = {"cleabs": cleabs, "nature": "Indifférenciée", "usage_1": "Résidentiel",
            "etat_de_l_objet": "En service", "date_modification": "2025-06-01T10:00:00Z",
            "construction_legere": False, "hauteur": None, "nombre_d_etages": None,
            "altitude_minimale_sol": None, "altitude_maximale_toit": None}
    return {"type": "Feature", "id": cleabs, "geometry": geometry, "properties": {**base, **props}}


BUILDINGS = [
    # Measured height (observed).
    # Roof altitudes and land-registry materials (brick walls, tiles): D032 detail.
    bati("BATIMENT0000000000000001", rect(20, 15, 32, 25), hauteur=14.4,
         altitude_minimale_sol=150.5, altitude_minimale_toit=164.9, altitude_maximale_toit=168.1,
         nombre_d_etages=4, materiaux_des_murs="40", materiaux_de_la_toiture="10",
         date_modification="2026-03-02T08:00:00Z"),
    # Courtyard block, height from roof and ground altitudes (derived).
    bati("BATIMENT0000000000000002", rect(-40, 10, -20, 30, holes=[(-34, 16, -26, 24)]),
         altitude_minimale_sol=149.0, altitude_maximale_toit=161.0, usage_1="Commercial et services"),
    # Floors only (estimated).
    bati("BATIMENT0000000000000003", rect(-30, -40, -20, -30), nombre_d_etages=2),
    # Nothing known (estimated default), crossing the AOI edge (clipped).
    bati("BATIMENT0000000000000004", rect(50, -10, 75, 5)),
    # Planned, not built: excluded.
    bati("BATIMENT0000000000000005", rect(5, -30, 12, -22), etat_de_l_objet="En projet",
         hauteur=9.0),
    # The address point is inside this one: the spawn must go elsewhere.
    bati("BATIMENT0000000000000006", rect(-6, 3, 6, 12), hauteur=8.0),
    # Adjoins 6 along E0 + 6: that wall is a party wall on both (no windows).
    bati("BATIMENT0000000000000007", rect(6, 3, 12, 12), hauteur=8.0, nombre_d_etages=2),
]


def troncon(cleabs, coords, **props):
    base = {"cleabs": cleabs, "nature": "Route à 1 chaussée", "importance": "4",
            "fictif": False, "position_par_rapport_au_sol": "0", "largeur_de_chaussee": None,
            "nom_voie_ban_gauche": "Rue de la Fixture", "acces_pieton": "Libre",
            "date_modification": "2026-02-02T21:15:55Z"}
    return {"type": "Feature", "id": cleabs,
            "geometry": {"type": "LineString",
                         "coordinates": [[E0 + e, N0 + n, 150.0] for e, n in coords]},
            "properties": {**base, **props}}


ROADS = [
    troncon("TRONROUT0000000000000001", [(-80, -5), (80, -5)], largeur_de_chaussee=6.0),
    troncon("TRONROUT0000000000000002", [(10, -60), (10, -5)], nature="Sentier",
            importance="6", nom_voie_ban_gauche=None),
    troncon("TRONROUT0000000000000003", [(-60, -50), (60, -50)], position_par_rapport_au_sol="-1",
            largeur_de_chaussee=7.0),
    troncon("TRONROUT0000000000000004", [(-60, 40), (60, 40)], fictif=True),
]


def _photo_jpeg() -> bytes:
    """A small real JPEG: grey ground, a lighter square (decodable by the pipeline)."""
    import io as _io

    from PIL import Image as _Image, ImageDraw as _Draw
    image = _Image.new("RGB", (600, 600), (92, 90, 86))
    _Draw.Draw(image).rectangle((380, 120, 500, 220), fill=(170, 90, 60))
    _Draw.Draw(image).rectangle((40, 420, 200, 560), fill=(70, 140, 55))  # a lawn
    out = _io.BytesIO()
    image.save(out, format="JPEG", quality=80)
    return out.getvalue()


FAKE_JPEG = _photo_jpeg()

# Canopy (height above ground) of the fixture: three trees, a mast, and building 1.
FIXTURE_TREES = [(-50.0, -20.0, 10.0, 3.0), (35.0, -35.0, 12.0, 3.5), (0.0, 35.0, 8.0, 2.5)]


def canopy_bil(params) -> bytes:
    import numpy as _np
    min_e, min_n, max_e, max_n = (float(v) for v in params["BBOX"].split(","))
    width, height = int(params["WIDTH"]), int(params["HEIGHT"])
    res = (max_e - min_e) / width
    cols = min_e + (_np.arange(width) + 0.5) * res - E0
    rows = max_n - (_np.arange(height) + 0.5) * res - N0
    ee, nn = _np.meshgrid(cols, rows)
    h = _np.zeros((height, width), dtype="<f4")
    for e, n, top, radius in FIXTURE_TREES:
        d2 = ((ee - e) ** 2 + (nn - n) ** 2) / radius ** 2
        h = _np.maximum(h, _np.where(d2 < 1, top * (1 - d2), 0))
    h[(_np.abs(ee + 10) < 0.5) & (_np.abs(nn + 45) < 0.5)] = 20.0  # a mast: 1 m², no crown
    h[(ee > 20) & (ee < 32) & (nn > 15) & (nn < 25)] = 16.0  # building 1's roof
    return h.astype("<f4").tobytes()


class SyntheticIGN:
    """Answers like the Géoplateforme, computed from the fixture above."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.fail: dict[str, int] = {}  # path prefix -> HTTP status to return
        self.nodata = True
        self.ortho: httpx.Response | None = None  # replaces the aerial image answer
        self.canopy: httpx.Response | None = None  # replaces the LiDAR heights answer

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        for prefix, status in self.fail.items():
            if path.startswith(prefix):
                return httpx.Response(status)
        params = request.url.params
        if path.startswith("/altimetrie/"):
            lons = [float(v) for v in params["lon"].split("|")]
            lats = [float(v) for v in params["lat"].split("|")]
            out = []
            for lon, lat in zip(lons, lats):
                e, n = aoi.to_projected(lon, lat)
                nodata = self.nodata and e - E0 > 55 and n - N0 > 55
                out.append(-99999.0 if nodata else round(ground(e, n), 2))
            return httpx.Response(200, json={"elevations": out})
        if path == "/wms-r/wms" and params["LAYERS"].startswith("IGNF_LIDAR-HD_MNH"):
            assert params["FORMAT"] == "image/x-bil;bits=32" and params["CRS"] == "EPSG:2154"
            return self.canopy or httpx.Response(200, content=canopy_bil(params),
                                                 headers={"content-type": "image/x-bil"})
        if path == "/wms-r/wms":
            assert params["CRS"] == "EPSG:2154" and params["REQUEST"] == "GetMap"
            assert params["LAYERS"] == "HR.ORTHOIMAGERY.ORTHOPHOTOS"
            assert params["WIDTH"] == params["HEIGHT"] == "600"  # 120 m at 0.2 m
            return self.ortho or httpx.Response(200, content=FAKE_JPEG,
                                                headers={"content-type": "image/jpeg"})
        if path == "/wfs/ows":
            assert params["SRSNAME"] == "EPSG:2154" and params["BBOX"].endswith("EPSG::2154")
            features = BUILDINGS if params["TYPENAMES"] == "BDTOPO_V3:batiment" else ROADS
            start, count = int(params["STARTINDEX"]), int(params["COUNT"])
            page = features[start:start + count]
            return httpx.Response(200, json={"type": "FeatureCollection", "features": page,
                                             "numberMatched": len(features),
                                             "numberReturned": len(page)})
        return httpx.Response(404)


@pytest.fixture
def ign(monkeypatch):
    fake = SyntheticIGN()
    monkeypatch.setattr(fetch, "transport", httpx.MockTransport(fake.handler))
    monkeypatch.setattr(fetch, "check_dns", False)
    monkeypatch.setattr(fetch, "_pace", _no_pace)
    geocode_limiter.reset()
    return fake


async def _no_pace(source_id):
    return None


ADDRESS_BODY = {
    "mode": "address", "radius_m": 50, "name": "Place du Capitole (fixture)", "style": "photo",
    "location": {"longitude": CAPITOLE["lon"], "latitude": CAPITOLE["lat"],
                 "source_id": "ign-geocodage"},
    "budget": {"mode": "LOCAL_ONLY", "currency": "USD", "maximum": "0"},
}


async def create_address_world(client, headers, body=None) -> dict:
    response = await client.post("/api/wf/v1/worlds", json=body or ADDRESS_BODY,
                                  headers={**headers, "Idempotency-Key": str(uuid.uuid4())})
    assert response.status_code == 202, response.text
    await drain_worker()
    return response.json()


async def run_tasks(run_id: str) -> dict[str, Task]:
    async with SessionLocal() as db:
        rows = (await db.execute(select(Task).where(Task.run_id == run_id))).scalars().all()
        return {t.key: t for t in rows}


async def get_snapshot(client, headers, ids) -> dict:
    url = f"/api/wf/v1/worlds/{ids['world_id']}/branches/{ids['branch_id']}/snapshot"
    response = await client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def by_id(scene: dict) -> dict[str, dict]:
    return {e["entity_id"]: e for e in scene["entities"]}


def provenance_of(entity: dict, field_name: str) -> dict:
    return next(p for p in entity["components"]["provenance"] if p["field"] == field_name)


async def test_address_world_from_offline_fixture(client, ign):
    _, headers = await make_user("geo@example.com")
    ids = await create_address_world(client, headers)
    assert ids["aoi"]["crs"] == "EPSG:2154" and ids["aoi"]["size_m"] == 120.0

    tasks = await run_tasks(ids["run_id"])
    assert {k: t.status for k, t in tasks.items()} == {k: "succeeded" for k in tasks}, \
        {k: (t.status, t.error) for k, t in tasks.items()}
    scene = await get_snapshot(client, headers, ids)
    assert scene["playable"] is True and scene["stable_revision_id"] == scene["revision_id"]
    entities = by_id(scene)

    # Every provenance record follows the contract.
    for entity in entities.values():
        for record in entity["components"].get("provenance", []):
            protocol.validate("provenance", record)

    # Terrain: real slope, h0 at the chosen point, filled no-data marked derived.
    terrain = entities["terrain"]
    assert abs(terrain["components"]["terrain"]["h0_m"] - 150.0) < 0.05
    relief = provenance_of(terrain, "elevation")
    assert relief["classification"] == "derived" and "complétés" in relief["method"]
    assert relief["source_id"] == "ign-rgealti" and relief["license_ref"] == "etalab-2.0"
    # Ground: the real aerial photograph, embedded in the terrain mesh, UVs north up.
    ground_ = provenance_of(terrain, "ground_appearance")
    assert ground_["classification"] == "observed" and ground_["source_id"] == "ign-bdortho"
    assert "0.20 m par pixel" in ground_["method"]
    assert terrain["components"]["terrain"]["imagery"] == "BD ORTHO 20 cm"
    terrain_glb = await client.get(
        f"/api/wf/v1/blobs/{scene['assets'][terrain['asset_ref']]['sha256']}", headers=headers)
    document = parse_glb(terrain_glb.content)
    assert document["images"][0]["mimeType"] == "image/jpeg"
    assert FAKE_JPEG in terrain_glb.content
    material = document["materials"][0]
    assert material["pbrMetallicRoughness"]["baseColorTexture"] == {"index": 0}
    assert "TEXCOORD_0" in document["meshes"][0]["primitives"][0]["attributes"]

    # Buildings: one entity per kept feature, ids from the source, CRS and frame exact.
    buildings = {eid: e for eid, e in entities.items() if eid.startswith("bati-")}
    assert sorted(e["components"]["geo"]["source_feature_id"] for e in buildings.values()) == [
        f"BATIMENT000000000000000{i}" for i in (1, 2, 3, 4, 6, 7)]  # 5 is "En projet"
    first = buildings["bati-000000000001"]
    x, y, z = first["transform"]["position_m"]
    assert (round(x, 2), round(z, 2)) == (26.0, -20.0)  # centre E0+26, N0+20; north is -Z
    # Base = lowest ground under the footprint: (20, 15) on a +4 % E / +2 % N slope.
    assert abs(y - (ground(E0 + 20, N0 + 15) - 150.0)) < 0.02
    assert provenance_of(first, "height_m")["classification"] == "observed"
    assert provenance_of(first, "footprint")["source_feature_id"] == "BATIMENT0000000000000001"
    assert provenance_of(first, "base_altitude_m")["classification"] == "derived"
    assert provenance_of(first, "facade")["classification"] == "fictional"
    assert provenance_of(buildings["bati-000000000002"], "height_m")["classification"] == "derived"
    assert provenance_of(buildings["bati-000000000003"], "height_m")["classification"] == "estimated"
    edge = buildings["bati-000000000004"]
    assert edge["components"]["geo"]["clipped"] is True
    assert provenance_of(edge, "height_m")["method"].startswith("hauteur inconnue")
    # The courtyard keeps its hole: footprint area 400 − 64 m².
    assert buildings["bati-000000000002"]["components"]["dimensions_footprint_m2"] == 336.0

    # Roads: tunnel and fictitious section excluded, widths observed or estimated.
    roads = {eid: e for eid, e in entities.items() if eid.startswith("voie-")}
    assert sorted(roads) == ["voie-000000000001", "voie-000000000002"]
    assert provenance_of(roads["voie-000000000001"], "width_m")["classification"] == "observed"
    assert provenance_of(roads["voie-000000000002"], "width_m")["classification"] == "estimated"
    # Over the photograph, roads are a translucent veil (the real roadway shows through).
    road_glb = await client.get(
        f"/api/wf/v1/blobs/{scene['assets'][roads['voie-000000000001']['asset_ref']]['sha256']}",
        headers=headers)
    assert parse_glb(road_glb.content)["materials"][0]["alphaMode"] == "BLEND"

    # Spawn: on the street, outside every footprint, grounded on the slope.
    spawn = entities["spawn-point"]
    sx, sy, sz = spawn["transform"]["position_m"]
    assert abs(sz - 5.0) <= 3.0  # the street runs along N0 − 5 (z = +5)
    assert abs(sy - (ground(E0 + sx, N0 - sz) - 150.0)) < 0.05
    assert spawn["components"]["play"]["require_interactions"] is False

    # World provenance: sources, licence, attribution with update dates, AOI with h0.
    world = scene["provenance"]
    assert world["mode"] == "real_address" and world["aoi"]["origin"]["h"] == terrain[
        "components"]["terrain"]["h0_m"]
    assert sorted(s["layer"] for s in world["sources"]) == ["buildings", "canopy", "ortho",
                                                            "relief", "roads"]
    assert world["ground_imagery"] == "observed" and world["unavailable"] == []
    assert all(s["license_ref"] == "etalab-2.0" for s in world["sources"])
    # One line per dataset, with its latest update (roads 2026-02-02 < buildings 2026-03-02).
    assert world["attribution"] == [
        "IGN — RGE ALTI®, mise à jour : 2024, production arrêtée (Licence Ouverte 2.0)",
        "IGN — BD TOPO®, mise à jour : 2026-03-02 (Licence Ouverte 2.0)",
        "IGN — BD ORTHO® 20 cm (couche HR.ORTHOIMAGERY.ORTHOPHOTOS), date de mise à jour "
        "non communiquée (Licence Ouverte 2.0)",
        "IGN — LiDAR HD® MNH 50 cm (couche IGNF_LIDAR-HD_MNH), date de mise à jour non "
        "communiquée (Licence Ouverte 2.0)",
    ]
    # Trees: the three crowns of the LiDAR fixture; the mast and the roof are not trees.
    vegetation = entities["vegetation"]
    assert vegetation["components"]["vegetation"]["trees"] == 3
    assert vegetation["components"]["collision"] == {"shape": "none"}
    assert provenance_of(vegetation, "height_m")["source_id"] == "ign-lidarhd"
    assert provenance_of(vegetation, "shape")["classification"] == "estimated"
    stats_ = tasks["vegetation"].result["stats"]
    assert stats_["rejected_small"] >= 1
    assert world["classification_counts"]["buildings.height.observed"] == 3

    # Detail (D032): measured roof height, land-registry materials, blind party walls.
    assert tasks["detail"].status == "succeeded"
    detail_ = first["components"]["detail"]
    assert detail_["roof"] == "hip" and detail_["roof_rise_m"] == pytest.approx(3.2)
    assert detail_["wall_material"] == "briques" and detail_["roof_material"] == "tuiles"
    assert provenance_of(first, "roof_height_m")["classification"] == "derived"
    assert provenance_of(first, "roof_shape")["classification"] == "estimated"
    assert provenance_of(first, "wall_material")["classification"] == "observed"
    assert provenance_of(first, "floors")["classification"] == "observed"
    assert first["asset_ref"].startswith("bati-000000000001-d")
    unknown = buildings["bati-000000000003"]
    assert provenance_of(unknown, "wall_material")["classification"] == "unknown"
    assert unknown["components"]["detail"]["roof"] == "flat"
    assert buildings["bati-000000000006"]["components"]["detail"]["party_walls"] == 1
    assert buildings["bati-000000000007"]["components"]["detail"]["party_walls"] == 1
    assert buildings["bati-000000000002"]["components"]["detail"]["shopfront"] is True
    # Roofs in the aerial photograph: each its own crop, simplified volumes excepted.
    assert first["components"]["detail"]["roof_photo"] is True
    roof_prov = provenance_of(first, "roof_appearance")
    assert roof_prov["classification"] == "observed" and roof_prov["source_id"] == "ign-bdortho"
    assert "photographie aérienne" in roof_prov["method"]
    first_glb = await client.get(
        f"/api/wf/v1/blobs/{scene['assets'][first['asset_ref']]['sha256']}", headers=headers)
    first_doc = parse_glb(first_glb.content)
    roof_mat = next(m for m in first_doc["materials"] if m["name"] == "geo-roof-photo")
    assert "baseColorTexture" in roof_mat["pbrMetallicRoughness"]
    assert first_doc["images"][0]["mimeType"] == "image/jpeg"
    assert tasks["detail"].result["stats"]["roof_photo"] >= 5
    assert world["classification_counts"]["detail.roof_photo"] >= 5
    assert world["classification_counts"]["detail.wall_material.observed"] == 1
    assert any("fichiers fonciers" in line for line in world["limits"])

    # The play gate judged the real surfaces, not the terrain's bounding box.
    report = tasks["validate"].result
    assert "terrain" in report["spawn"]["exact_surfaces"]
    assert all(c["ok"] for c in report["checks"])

    # Raw data is cached and readable through the world (ACL).
    async with SessionLocal() as db:
        records = (await db.execute(select(GeoAcquisition))).scalars().all()
    assert len(records) == 5
    for record in records:
        raw = await client.get(f"/api/wf/v1/blobs/{record.sha256}", headers=headers)
        assert raw.status_code == 200
        assert raw.headers["content-type"].startswith(record.media_type)


async def test_same_place_twice_downloads_once(client, ign):
    _, headers = await make_user("geo@example.com")
    await create_address_world(client, headers)
    first = len(ign.requests)
    assert first > 3  # relief chunks + two WFS layers
    ids = await create_address_world(client, headers, {**ADDRESS_BODY, "name": "Bis"})
    assert len(ign.requests) == first  # every acquisition reused from the cache
    tasks = await run_tasks(ids["run_id"])
    assert all(tasks[k].result["reused"] for k in ("fetch_relief", "fetch_buildings",
                                                   "fetch_roads", "fetch_ortho", "fetch_canopy"))
    assert all(t.status == "succeeded" for t in tasks.values())


async def test_relief_unavailable_falls_back_to_flat_and_says_so(client, ign):
    _, headers = await make_user("geo@example.com")
    ign.fail["/altimetrie/"] = 400  # not retryable
    ids = await create_address_world(client, headers)
    tasks = await run_tasks(ids["run_id"])
    assert all(t.status == "succeeded" for t in tasks.values()), \
        {k: (t.status, t.error) for k, t in tasks.items()}
    scene = await get_snapshot(client, headers, ids)
    terrain = by_id(scene)["terrain"]
    assert terrain["components"]["terrain"]["flat"] is True
    assert provenance_of(terrain, "elevation")["classification"] == "estimated"
    # Flat at the median ground altitude given by BD TOPO (buildings 2 and 1: 149.0, 150.5).
    assert terrain["components"]["terrain"]["h0_m"] == 150.5
    assert scene["provenance"]["unavailable"][0]["layer"] == "relief"
    assert all(provenance_of(e, "base_altitude_m")["classification"] == "estimated"
               for eid, e in by_id(scene).items() if eid.startswith("bati-"))


async def test_stylized_place_draws_the_measured_layout_in_the_game_palette(client, ign):
    _, headers = await make_user("geo@example.com")
    body = {**ADDRESS_BODY, "style": "stylized"}
    ids = await create_address_world(client, headers, body)
    tasks = await run_tasks(ids["run_id"])
    assert all(t.status == "succeeded" for t in tasks.values()), \
        {k: (t.status, t.error) for k, t in tasks.items()}
    scene = await get_snapshot(client, headers, ids)
    entities = by_id(scene)
    terrain = entities["terrain"]
    assert terrain["components"]["terrain"]["style"] == "stylized"
    ground_ = provenance_of(terrain, "ground_appearance")
    assert ground_["classification"] == "derived" and "pelouses" in ground_["method"]
    stats = tasks["terrain"].result["ground"]
    assert stats["road"] > 3 and stats["grass"] > 1 and stats["curb"] > 0
    document = parse_glb((await client.get(
        f"/api/wf/v1/blobs/{scene['assets'][terrain['asset_ref']]['sha256']}",
        headers=headers)).content)
    assert document["images"][0]["mimeType"] == "image/png"
    assert document["materials"][0]["name"] == "geo-ground-stylized"
    # Roads: opaque, exactly the colour painted under them; roofs are not photographs.
    road = entities["voie-000000000001"]
    road_doc = parse_glb((await client.get(
        f"/api/wf/v1/blobs/{scene['assets'][road['asset_ref']]['sha256']}",
        headers=headers)).content)
    assert road_doc["materials"][0]["name"] == "geo-road-stylized"
    assert "alphaMode" not in road_doc["materials"][0]
    assert not any(e["components"].get("detail", {}).get("roof_photo")
                   for e in entities.values())
    world = scene["provenance"]
    assert world["render_style"] == "stylized" and world["ground_imagery"] == "stylized"
    # Facades: kit pieces from the Blender-built kit, game palette, layout announced fictional.
    dressed = [e for e in entities.values() if e["components"].get("detail")
               and not e["components"]["detail"]["simplified"]]
    assert dressed
    kinds: set[str] = set()
    for entity in dressed:
        assert entity["components"]["detail"]["roof_style"] in (
            "tuiles", "ardoises", "zinc", "toit plat")
        assert "kit Blender" in provenance_of(entity, "facade")["method"]
        assert provenance_of(entity, "roof_appearance")["classification"] in (
            "derived", "fictional")
        doc = parse_glb((await client.get(
            f"/api/wf/v1/blobs/{scene['assets'][entity['asset_ref']]['sha256']}",
            headers=headers)).content)
        names = {m["name"] for m in doc["materials"]}
        assert {"geo-wall-stylized", "geo-roof-stylized"} <= names
        assert "images" not in doc and "wf/glass" not in names
        kinds |= names
    assert {"kit/frame", "kit/glass", "kit/cornice"} <= kinds
    assert tasks["detail"].result["stats"]["roof_style"]


def test_facade_kit_pieces_face_out_of_the_wall():
    from app.domain.worldfactory.geo import facade
    kit = facade.load_kit()
    assert {"window", "window-shutters", "window-rail", "door", "shop", "cornice",
            "string-course"} <= set(kit.pieces)
    look = facade.look("batiment.1", "4", 6_280_000, 3)
    assert look.region == "sud" and look.wall in facade.WALL_CODES["4"]
    # Wall along +x (a=(0,0) -> b=(9,0)): outward normal is -z in the building frame.
    assembly = facade.Assembly(kit, look)
    assert facade.dress_wall(assembly, (0.0, 0.0), (9.0, 0.0), 0.0, 9.0, 3, True, False, 3.0)
    assert assembly.pieces["shop"] == 3 and assembly.pieces["cornice"] == 1
    for part in assembly.parts():
        zs = part.positions[2::3]
        assert max(zs) <= 1e-3 and min(zs) > -1.2, part.name  # in front of the wall only
        # Front faces point outwards: winding agrees with the stored normals.
        p, n = part.positions, part.normals
        for i in range(0, len(part.indices), 3):
            a, b, c = (part.indices[i + k] for k in range(3))
            u = [p[3 * b + k] - p[3 * a + k] for k in range(3)]
            v = [p[3 * c + k] - p[3 * a + k] for k in range(3)]
            cross = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
                     u[0] * v[1] - u[1] * v[0])
            dot = sum(cross[k] * (n[3 * a + k] + n[3 * b + k] + n[3 * c + k]) for k in range(3))
            assert dot >= -1e-6, part.name
    assert facade.roof_class((190, 100, 70)) == "tuiles"
    assert facade.roof_class((70, 75, 85)) == "ardoises"


async def test_lidar_unavailable_gives_no_trees_and_says_so(client, ign):
    _, headers = await make_user("geo@example.com")
    ign.canopy = httpx.Response(200, content=b"<ServiceExceptionReport/>",
                                headers={"content-type": "text/xml"})
    ids = await create_address_world(client, headers)
    tasks = await run_tasks(ids["run_id"])
    assert all(t.status == "succeeded" for t in tasks.values()), \
        {k: (t.status, t.error) for k, t in tasks.items()}
    assert tasks["vegetation"].result["empty"] is True
    scene = await get_snapshot(client, headers, ids)
    assert "vegetation" not in by_id(scene)
    [missing] = scene["provenance"]["unavailable"]
    assert missing["layer"] == "canopy" and "raster de hauteurs invalide" in missing["reason"]


def test_stylized_ground_texture_classes():
    from shapely.geometry import box as box_

    from app.domain.worldfactory.geo import stylize
    png, stats = stylize.ground_texture((0.0, 0.0, 40.0, 40.0),
                                        [(box_(0, 15, 40, 25), False), (box_(5, 0, 7, 40), True)],
                                        None)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert stats["grass"] == 0.0  # no photograph: no lawn guessed
    assert 20 < stats["road"] + stats["curb"] < 30 and 3 < stats["path"] < 6
    assert stylize.srgb_to_linear((255, 255, 255)) == (1.0, 1.0, 1.0)


@pytest.mark.parametrize("failure", ["http", "xml"])
async def test_aerial_photo_unavailable_gives_plain_ground_and_says_so(client, ign, failure):
    _, headers = await make_user("geo@example.com")
    if failure == "http":
        ign.ortho = httpx.Response(400)  # not retryable (the LiDAR heights still answer)
    else:  # a WMS error document served with HTTP 200
        ign.ortho = httpx.Response(200, content=b"<ServiceExceptionReport/>",
                                   headers={"content-type": "text/xml"})
    ids = await create_address_world(client, headers)
    tasks = await run_tasks(ids["run_id"])
    assert all(t.status == "succeeded" for t in tasks.values()), \
        {k: (t.status, t.error) for k, t in tasks.items()}
    scene = await get_snapshot(client, headers, ids)
    terrain = by_id(scene)["terrain"]
    ground_ = provenance_of(terrain, "ground_appearance")
    assert ground_["classification"] == "unknown" and "indisponible" in ground_["method"]
    assert terrain["components"]["terrain"]["imagery"] is None
    assert scene["provenance"]["ground_imagery"] == "unavailable"
    assert [u["layer"] for u in scene["provenance"]["unavailable"]] == ["ortho"]
    if failure == "xml":
        assert "image aérienne invalide" in scene["provenance"]["unavailable"][0]["reason"]
    document = parse_glb((await client.get(
        f"/api/wf/v1/blobs/{scene['assets'][terrain['asset_ref']]['sha256']}",
        headers=headers)).content)
    assert "images" not in document
    road = by_id(scene)["voie-000000000001"]
    road_doc = parse_glb((await client.get(
        f"/api/wf/v1/blobs/{scene['assets'][road['asset_ref']]['sha256']}",
        headers=headers)).content)
    assert "alphaMode" not in road_doc["materials"][0]  # opaque roads without the photo


def test_lean_is_measured_on_the_photograph_and_roofs_follow_it():
    """Roofs drawn shifted by k·h on a synthetic photo: k is found back, crops follow."""
    import io as _io

    from PIL import Image as _Image, ImageDraw as _Draw

    from app.domain.worldfactory.geo import imagery
    ke, kn, res = 0.12, -0.2, 0.2  # 0.12 m east and 0.2 m south per metre of height
    image = _Image.new("RGB", (600, 600), (80, 82, 78))
    draw = _Draw.Draw(image)
    samples = []
    blocks = [(10, 10, 30, 22, 18.0), (60, 15, 80, 45, 24.0), (20, 60, 50, 75, 12.0),
              (75, 70, 100, 95, 30.0), (35, 90, 55, 110, 9.0)]
    for x0, y0, x1, y1, h in blocks:  # metres from the south-west corner
        dx, dy = ke * h, kn * h
        draw.rectangle(((x0 + dx) / res, (120 - (y1 + dy)) / res,
                        (x1 + dx) / res, (120 - (y0 + dy)) / res), fill=(190, 100, 70))
        for i in range(int((x1 - x0) / 0.5)):
            samples += [(x0 + i * 0.5, y0, h), (x0 + i * 0.5, y1, h)]
        for i in range(int((y1 - y0) / 0.5)):
            samples += [(x0, y0 + i * 0.5, h), (x1, y0 + i * 0.5, h)]
    out = _io.BytesIO()
    image.save(out, format="JPEG", quality=90)
    photo = imagery.decode(out.getvalue(), (0.0, 0.0, 120.0, 120.0))
    lean = imagery.estimate_lean(photo, samples)
    assert lean.measured and lean.gain > 1.5
    assert abs(lean.ke - ke) <= 0.02 and abs(lean.kn - kn) <= 0.02
    assert "recalés" in lean.describe()
    # The crop of the tallest roof is taken where it appears, not over its footprint.
    crop = imagery.roof_crop(photo, [(75, 70, 30.0), (100, 95, 30.0)], lean)
    assert crop is not None
    assert abs(crop.bbox[0] - (75 + ke * 30 - 0.5)) < 0.5
    assert abs(crop.bbox[1] - (70 + kn * 30 - 0.5)) < 0.5
    # Too few outline samples: not measurable, taken as zero, said so.
    small = imagery.estimate_lean(photo, samples[:50])
    assert not small.measured and (small.ke, small.kn) == (0.0, 0.0)
    assert "non mesurable" in small.describe()
    with pytest.raises(ValueError):
        imagery.decode(b"\xff\xd8\xff not a picture", (0, 0, 1, 1))


async def test_buildings_unavailable_fails_explicitly(client, ign):
    _, headers = await make_user("geo@example.com")
    ign.fail["/wfs/"] = 400
    ids = await create_address_world(client, headers)
    tasks = await run_tasks(ids["run_id"])
    assert tasks["fetch_buildings"].status == "failed"
    assert "geo_unavailable" in tasks["fetch_buildings"].error
    assert tasks["buildings"].status == "skipped" and tasks["validate"].status == "skipped"
    # Never a silent switch to invented data: no building, no stable world.
    scene = await get_snapshot(client, headers, ids)
    assert not any(e["entity_id"].startswith("bati-") for e in scene["entities"])
    assert scene["stable_revision_id"] is None


async def test_address_world_creation_is_validated(client, ign, monkeypatch):
    _, headers = await make_user("geo@example.com")

    async def post(body):
        return await client.post("/api/wf/v1/worlds", json=body,
                                 headers={**headers, "Idempotency-Key": str(uuid.uuid4())})

    outside = {**ADDRESS_BODY, "location": {"longitude": -61.53, "latitude": 16.24,
                                            "source_id": "ign-geocodage"}}
    assert (await post(outside)).json()["code"] == "outside_coverage"
    swapped = {**ADDRESS_BODY, "location": {"longitude": CAPITOLE["lat"],
                                            "latitude": CAPITOLE["lon"],
                                            "source_id": "ign-geocodage"}}
    assert (await post(swapped)).json()["code"] == "outside_coverage"
    unknown = {**ADDRESS_BODY, "location": {**ADDRESS_BODY["location"], "source_id": "google"}}
    assert (await post(unknown)).json()["code"] == "unknown_location_source"
    assert (await post({**ADDRESS_BODY, "radius_m": 250})).status_code == 422
    assert (await post({k: v for k, v in ADDRESS_BODY.items() if k != "location"})
            ).status_code == 422
    monkeypatch.setenv("WF_GEO_NETWORK", "false")
    get_wf_settings.cache_clear()
    try:
        assert (await post(ADDRESS_BODY)).status_code == 503
    finally:
        get_wf_settings.cache_clear()
    assert ign.requests == []  # nothing was fetched for refused requests


async def test_blender_enrichment_is_refused_on_a_real_place(client, ign):
    _, headers = await make_user("geo@example.com")
    ids = await create_address_world(client, headers)
    url = f"/api/wf/v1/worlds/{ids['world_id']}/branches/{ids['branch_id']}/enrich"
    response = await client.post(url, headers={**headers, "Idempotency-Key": str(uuid.uuid4())})
    assert response.status_code == 422, response.text
    assert response.json()["code"] == "not_available_for_real_place"


async def test_other_tenant_cannot_read_the_place(client, ign):
    _, headers = await make_user("geo@example.com")
    ids = await create_address_world(client, headers)
    _, other = await make_user("other@example.com")
    assert (await client.get(f"/api/wf/v1/worlds/{ids['world_id']}", headers=other)
            ).status_code == 404
    async with SessionLocal() as db:
        sha = (await db.execute(select(GeoAcquisition.sha256).limit(1))).scalar_one()
    assert (await client.get(f"/api/wf/v1/blobs/{sha}", headers=other)).status_code == 404


# ------------------------------------------------------------- pure geometry

def test_building_mesh_is_closed_outward_and_keeps_holes():
    hole = Polygon_([(-3, -3), (3, -3), (3, 3), (-3, 3)])
    outer = Polygon_([(-8, -8), (8, -8), (8, 8), (-8, 8)], [list(hole.exterior.coords)])
    plan_ = build.BuildingPlan("bati-x", "X", (0, 0, 0), [outer], 10.0, False, False, {})
    triangles = read_triangles_(plan_.glb())
    roof = [t for t in triangles if all(abs(p[1] - 10.0) < 1e-6 for p in t)]
    assert round(sum(_area_xz(t) for t in roof), 3) == 256 - 36
    # A ray inside the courtyard finds no roof; on the block it finds the roof.
    assert height_at_(triangles, 0.0, 0.0) is None
    assert height_at_(triangles, 5.5, 0.0) == pytest.approx(10.0)


def test_terrain_mesh_matches_the_height_function():
    area = aoi.compute(CAPITOLE["lon"], CAPITOLE["lat"], 50)
    descriptor = acquire.relief_descriptor(area)
    grid = descriptor["grid"]
    assert grid["cols"] == grid["rows"] == 61 and grid["spacing_m"] == 2.0
    points = acquire.grid_points(grid)
    relief = {"grid": grid, "elevations": [ground(e, n) for e, n in points]}
    terrain = build.make_terrain(area, relief)
    triangles = read_triangles_(build.terrain_glb(terrain))
    for x, z in ((0.0, 0.0), (13.3, -27.1), (-49.9, 41.2)):
        expected = ground(area["origin"]["e"] + x, area["origin"]["n"] - z) - terrain.h0
        assert terrain.height_local(x, z) == pytest.approx(expected, abs=1e-6)
        assert height_at_(triangles, x, z) == pytest.approx(expected, abs=1e-3)


def test_spawn_gate_uses_real_surfaces_on_a_slope():
    """On a 30 m relief the terrain's bounding box covers the spawn: the old
    box test would refuse it; the exact surface accepts it."""
    flat = {"entity_id": "terrain", "parent_id": None, "asset_ref": "t@1.0.0",
            "transform": {"position_m": [0, 0, 0], "rotation_deg": [0, 0, 0], "scale": [1, 1, 1]},
            "overrides": {}, "components": {"collision": {"shape": "mesh"}},
            "initial_state": {}, "chunk_id": "aoi"}
    spawn = {**flat, "entity_id": "spawn-point", "asset_ref": "s@1.0.0",
             "transform": {**flat["transform"], "position_m": [0, 2.02, 0]},
             "components": {"collision": {"shape": "none"}, "spawn": {"yaw_deg": 0},
                            "play": {"require_interactions": False,
                                     "bounds_m": {"min": [-60, -50, -60], "max": [60, 90, 60]}}}}
    scene = {"entities": [flat, spawn], "assets": {
        "t@1.0.0": {"media_type": "model/gltf-binary"}, "s@1.0.0": {"media_type": "model/gltf-binary"}}}
    bounds = {"t@1.0.0": [[-60, -15, -60], [60, 15, 60]]}
    boxed = gameplay.validate_scene(scene, bounds)
    assert not boxed["ok"]
    samples = [2.0 + 0.04 * (x) for x, _ in gameplay.capsule_samples(0, 0)]
    exact = gameplay.validate_scene(scene, bounds, {"terrain": samples})
    assert exact["ok"], exact["checks"]


from shapely.geometry import Polygon as Polygon_  # noqa: E402

from app.domain.worldfactory.generators.glb import height_at as height_at_  # noqa: E402
from app.domain.worldfactory.generators.glb import read_triangles as read_triangles_  # noqa: E402


def _area_xz(t):
    (ax, _, az), (bx, _, bz), (cx, _, cz) = t
    return abs((bx - ax) * (cz - az) - (cx - ax) * (bz - az)) / 2


# --------------------------------------------------------------- D032 detail

def _plan(entity_id, polygon, height=10.0, position=(0.0, 0.0, 0.0), **attributes):
    return build.BuildingPlan(entity_id, entity_id.upper(), position, [polygon], height, False,
                              False, {"provenance": []}, {}, attributes)


def _flat_terrain():
    area = aoi.compute(CAPITOLE["lon"], CAPITOLE["lat"], 50)
    return area, build.make_terrain(area, None, 150.0)


def test_land_registry_material_codes():
    source = build.SourceRef("ign-bdtopo", "v", None, "etalab-2.0")
    m, label, p = detail.material_from_code("40", detail.WALL_MATERIALS, "wall_material",
                                            source, "F", detail.FALLBACK_WALL)
    assert (m.name, label, p["classification"]) == ("wf/brick-red", "briques", "observed")
    m, label, p = detail.material_from_code("34", detail.WALL_MATERIALS, "wall_material",
                                            source, "F", detail.FALLBACK_WALL)
    assert label == "béton + briques" and m.name == "wf/plaster-grey" and "seul" in p["method"]
    for code in ("", None, "00"):
        m, label, p = detail.material_from_code(code, detail.ROOF_MATERIALS, "roof_material",
                                                source, "F", detail.FALLBACK_ROOF)
        assert m is detail.FALLBACK_ROOF and label is None and p["classification"] == "unknown"
    m, label, _ = detail.material_from_code("10", detail.ROOF_MATERIALS, "roof_material",
                                            source, "F", detail.FALLBACK_ROOF)
    assert (m.name, label) == ("wf/roof-tiles", "tuiles")


def test_hip_roof_follows_the_measured_rise_and_covers_the_footprint():
    area, terrain = _flat_terrain()
    plan_ = _plan("bati-a", Polygon_([(-6, -4), (6, -4), (6, 4), (-6, 4)]), height=10.0,
                  hauteur=10.0, altitude_minimale_sol=150.0, altitude_minimale_toit=160.0,
                  altitude_maximale_toit=163.0, nombre_d_etages=3, materiaux_des_murs="10",
                  materiaux_de_la_toiture="20")
    source = build.SourceRef("ign-bdtopo", "v", None, "etalab-2.0")
    (item,), stats = detail.plan_details(area, [plan_], terrain, source)
    assert item.roof.rise_m == 3.0 and stats["roof"] == {"derived": 1}
    triangles = read_triangles_(item.glb())
    roof = [t for t in triangles if min(p[1] for p in t) >= 10.0 - 1e-6
            and abs(_area_xz(t)) > 0]
    assert sum(_area_xz(t) for t in roof) == pytest.approx(96.0, abs=1e-3)
    # Ridge along the long axis, eaves at the outline, slope in between.
    assert height_at_(triangles, 0.0, 0.0) == pytest.approx(13.0, abs=0.05)
    assert height_at_(triangles, 1.5, 0.0) == pytest.approx(13.0, abs=0.1)
    assert height_at_(triangles, 0.0, 2.0) == pytest.approx(11.5, abs=0.15)
    assert height_at_(triangles, 0.0, 3.99) == pytest.approx(10.0, abs=0.1)


def test_flat_roof_when_rise_is_small_or_unknown():
    area, terrain = _flat_terrain()
    source = build.SourceRef("ign-bdtopo", "v", None, "etalab-2.0")
    square = Polygon_([(-5, -5), (5, -5), (5, 5), (-5, 5)])
    small = _plan("bati-s", square, hauteur=10.0, altitude_minimale_toit=160.0,
                  altitude_maximale_toit=160.3)
    unknown = _plan("bati-u", square)
    (s_, u_), stats = detail.plan_details(area, [small, _plan("bati-u", translate_(square, 30, 0),
                                                              position=(0, 0, 0))], terrain, source)
    assert s_.roof.rise_m == 0 and s_.roof.provenance[1]["classification"] == "derived"
    assert u_.roof.rise_m == 0 and u_.roof.provenance[0]["classification"] == "unknown"
    assert unknown.attributes == {}


def test_party_walls_stay_blind_and_open_walls_get_windows():
    area, terrain = _flat_terrain()
    source = build.SourceRef("ign-bdtopo", "v", None, "etalab-2.0")
    left = _plan("bati-l", Polygon_([(-6, -4), (0, -4), (0, 4), (-6, 4)]), hauteur=10.0,
                 nombre_d_etages=3)
    right = _plan("bati-r", Polygon_([(0, -4), (6, -4), (6, 4), (0, 4)]), hauteur=10.0,
                  nombre_d_etages=3)
    (l_, r_), stats = detail.plan_details(area, [left, right], terrain, source)
    assert stats["party_walls"] == 2
    shared = [w for w in l_.walls if w.party]
    assert len(shared) == 1 and shared[0].a[0] == shared[0].b[0] == 0
    glb = parse_glb_(l_.glb())
    names = [m["name"] for m in glb["materials"]]
    assert "wf/glass" in names
    triangles = read_triangles_(l_.glb())
    panes_on_shared_wall = [t for t in triangles if all(abs(p[0] - 0.03) < 1e-3 for p in t)]
    assert panes_on_shared_wall == []
    panes_west = [t for t in triangles if all(abs(p[0] + 6.03) < 1e-3 for p in t)]
    assert len(panes_west) == 2 * 2 * 3  # 2 bays x 3 floors, two triangles each


def test_detail_glb_has_metric_uvs():
    area, terrain = _flat_terrain()
    source = build.SourceRef("ign-bdtopo", "v", None, "etalab-2.0")
    (item,), _ = detail.plan_details(
        area, [_plan("bati-a", Polygon_([(-6, -4), (6, -4), (6, 4), (-6, 4)]), hauteur=10.0)],
        terrain, source)
    document = parse_glb_(item.glb())
    assert all("TEXCOORD_0" in p["attributes"] for p in document["meshes"][0]["primitives"])


from shapely.affinity import translate as translate_  # noqa: E402

from app.domain.worldfactory.generators.glb import parse_glb as parse_glb_  # noqa: E402
from app.domain.worldfactory.geo import detail  # noqa: E402


def test_clipped_building_keeps_the_real_roof_slopes_and_closes_the_cut():
    area, terrain = _flat_terrain()
    source = build.SourceRef("ign-bdtopo", "v", None, "etalab-2.0")
    whole = Polygon_([(-6, -4), (6, -4), (6, 4), (-6, 4)])
    kept = Polygon_([(5, -4), (6, -4), (6, 4), (5, 4)])  # a 1 m strip left by the cut
    plan_ = _plan("bati-c", kept, hauteur=10.0, altitude_minimale_toit=160.0,
                  altitude_maximale_toit=163.0)
    plan_.outline = [whole]
    (item,), _ = detail.plan_details(area, [plan_], terrain, source)
    assert item.roof.rise_m == 3.0  # not capped by the 1 m strip
    triangles = read_triangles_(item.glb())
    # The roof follows the whole building: 1 m from its end the hip is 1 m deep.
    assert height_at_(triangles, 5.5, 0.0) == pytest.approx(10.0 + 3.0 * 0.5 / 4, abs=0.1)
    # The wall on the cut (x = 5) rises to the roof's profile: no opening at the edge.
    cut = [p for t in triangles for p in t if abs(p[0] - 5.0) < 1e-6]
    assert max(p[1] for p in cut) == pytest.approx(10.0 + 3.0 * 1.0 / 4, abs=0.05)


def test_towers_and_monuments_stay_honest_simplified_volumes():
    """BD TOPO gives the Eiffel Tower as nested footprints x height ("Tour,
    donjon"): no invented floors, windows or facade, and the shape is unknown."""
    area, terrain = _flat_terrain()
    source = build.SourceRef("ign-bdtopo", "v", None, "etalab-2.0")
    base = _plan("bati-base", Polygon_([(-30, -30), (30, -30), (30, 30), (-30, 30)]),
                 height=41.9, hauteur=41.9, nature="Tour, donjon")
    top = _plan("bati-top", Polygon_([(-6, -6), (6, -6), (6, 6), (-6, 6)]), height=286.4,
                hauteur=286.4, nature="Tour, donjon")
    house = _plan("bati-house", Polygon_([(40, 0), (48, 0), (48, 8), (40, 8)]), height=9.0,
                  hauteur=9.0, nature="Indifférenciée")
    plans = [base, top, house]
    for plan_ in plans:
        plan_.components["label"] = "Bâtiment — indifférencié"
    (b_, t_, h_), stats = detail.plan_details(area, plans, terrain, source)
    assert stats["simplified"] == 2
    for item in (b_, t_):
        assert item.floors == 0 and item.components["detail"]["simplified"] is True
        assert item.components["label"] == "Tour, donjon — volume simplifié"
        facade = next(p for p in item.components["provenance"] if p["field"] == "facade")
        assert facade["classification"] == "unknown" and "emboîtées" in facade["method"]
        assert "wf/glass" not in [m["name"] for m in parse_glb_(item.glb())["materials"]]
    assert h_.floors == 3 and h_.components["detail"]["simplified"] is False
    assert "wf/glass" in [m["name"] for m in parse_glb_(h_.glb())["materials"]]
