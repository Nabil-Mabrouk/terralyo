"""M6 — real address against the real IGN Géoplateforme (opt-in, network).

Skipped by default (the suite has no network). Run on purpose:
    WF_GEO_LIVE=1 pytest tests/domain/test_m6_live.py -s
Public place only (Place du Capitole, Toulouse); writes a JSON summary to
WF_GEO_LIVE_REPORT if set (evidence/M6).
"""

import json
import os
import time
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.domain.worldfactory import protocol
from app.domain.worldfactory.models import GeoAcquisition, Task
from tests.domain.conftest import drain_worker, make_user

pytestmark = [pytest.mark.anyio,
              pytest.mark.skipif(os.environ.get("WF_GEO_LIVE") != "1",
                                 reason="réseau : WF_GEO_LIVE=1 pour interroger l'IGN")]


async def test_real_address_world_from_ign(client):
    _, headers = await make_user("live@example.com")
    started = time.perf_counter()
    # Another public place: WF_GEO_LIVE_QUERY / WF_GEO_LIVE_EXPECT / WF_GEO_LIVE_RADIUS.
    query = os.environ.get("WF_GEO_LIVE_QUERY", "Place du Capitole, Toulouse")
    expect = os.environ.get("WF_GEO_LIVE_EXPECT", "Capitole")
    geocoded = await client.post("/api/wf/v1/geocode", headers=headers,
                                 json={"q": query, "limit": 3})
    assert geocoded.status_code == 200, geocoded.text
    candidate = geocoded.json()["candidates"][0]
    assert candidate["covered"] and expect in candidate["label"]
    radius = float(os.environ.get("WF_GEO_LIVE_RADIUS", "50"))
    style = os.environ.get("WF_GEO_LIVE_STYLE", "stylized")

    response = await client.post("/api/wf/v1/worlds", headers={
        **headers, "Idempotency-Key": str(uuid.uuid4())}, json={
        "mode": "address", "radius_m": radius, "name": candidate["label"],
        "location": candidate["location"], "style": style,
        "budget": {"mode": "LOCAL_ONLY", "currency": "USD", "maximum": "0"}})
    assert response.status_code == 202, response.text
    ids = response.json()
    await drain_worker(max_steps=80)
    elapsed = time.perf_counter() - started

    async with SessionLocal() as db:
        tasks = {t.key: t for t in (await db.execute(
            select(Task).where(Task.run_id == ids["run_id"]))).scalars().all()}
        acquisitions = (await db.execute(select(GeoAcquisition))).scalars().all()
    assert all(t.status == "succeeded" for t in tasks.values()), \
        {k: (t.status, t.error) for k, t in tasks.items()}
    url = f"/api/wf/v1/worlds/{ids['world_id']}/branches/{ids['branch_id']}/snapshot"
    scene = (await client.get(url, headers=headers)).json()
    assert scene["playable"] and scene["stable_revision_id"] == scene["revision_id"]
    entities = scene["entities"]
    for entity in entities:
        for record in entity["components"].get("provenance", []):
            protocol.validate("provenance", record)
    buildings = [e for e in entities if e["entity_id"].startswith("bati-")]
    roads = [e for e in entities if e["entity_id"].startswith("voie-")]
    assert len(buildings) >= 5 and roads
    assert all("detail" in e["components"] for e in buildings)

    def classes(items, field):
        out: dict[str, int] = {}
        for e in items:
            for p in e["components"]["provenance"]:
                if p["field"] == field:
                    out[p["classification"]] = out.get(p["classification"], 0) + 1
        return out

    terrain = next(e for e in entities if e["entity_id"] == "terrain")["components"]["terrain"]
    # Ground: the real aerial photograph (BD ORTHO), a JPEG of 20 cm pixels, drawn as
    # is (photo) or used to find the lawns of the stylised ground.
    assert terrain["imagery"] == ("sol stylisé" if style == "stylized" else "BD ORTHO 20 cm"), \
        scene["provenance"]["unavailable"]
    ortho = next(a for a in acquisitions if a.source_id == "ign-bdortho")
    assert ortho.media_type == "image/jpeg" and ortho.size_bytes > 10_000
    summary = {
        "place": candidate["label"], "candidate_precision": candidate["precision"],
        "candidate_note": candidate["precision_note"], "location": candidate["location"],
        "suggested_radius_m": candidate.get("suggested_radius_m"),
        "aoi": ids["aoi"], "elapsed_s": round(elapsed, 1),
        "terrain": terrain, "buildings": len(buildings), "roads": len(roads),
        "building_height": classes(buildings, "height_m"),
        "road_width": classes(roads, "width_m"),
        "roof_height": classes(buildings, "roof_height_m"),
        "wall_material": classes(buildings, "wall_material"),
        "roof_material": classes(buildings, "roof_material"),
        "style": style, "detail": tasks["detail"].result["stats"],
        "trees": (tasks["vegetation"].result or {}).get("stats"),
        "spawn": next(e for e in entities if e["entity_id"] == "spawn-point")["transform"],
        "attribution": scene["provenance"]["attribution"],
        "acquisitions": [{"source_id": a.source_id, "dataset": a.dataset,
                          "feature_count": a.feature_count, "size_bytes": a.size_bytes,
                          "source_updated": a.source_updated} for a in acquisitions],
        "tasks_ms": {k: (t.result or {}).get("duration_ms") for k, t in tasks.items()},
        "gate": tasks["validate"].result["checks"],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    target = os.environ.get("WF_GEO_LIVE_REPORT")
    if target:
        Path(target).write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                encoding="utf-8")
