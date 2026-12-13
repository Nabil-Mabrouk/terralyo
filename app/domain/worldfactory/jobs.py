"""Worker jobs executed outside the API process (M5): Blender and browser.

A job is described by its task inputs (`inputs["job"]`), never by code:
- blender: approved script name + JSON parameters (registry.SCHEMAS) and the
  catalogue refs its assets will be published under;
- capture / perf: the revision to render and the cameras (browser worker).

The same job runs either in a local worker that has the capability
(`HANDLERS`, in-process) or in a remote agent (remote.py: claim, upload,
complete). Both end in `finalize_*`, which checks the uploaded blobs and
publishes catalogue versions; nothing is published from a worker's say-so.

Cache: a Blender job's cache key covers the approved bundle hash, Blender's
pinned version, the script and its parameters. If every asset of a job is
already catalogued with that key, the plan uses `catalogue.reuse` (CPU)
instead of dispatching Blender at all.
"""

import hashlib
import json
import tempfile
import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.worldfactory import catalogue, protocol
from app.domain.worldfactory.blender import registry
from app.domain.worldfactory.blobs import put_blob, read_blob_bytes
from app.domain.worldfactory.errors import WFError, unprocessable
from app.domain.worldfactory.generators.glb import glb_bounds, parse_glb
from app.domain.worldfactory.models import Blob, Task
from app.domain.worldfactory.runs import TaskContext, TaskOutcome, report_progress

# What each script publishes: asset key -> (category, tags).
OUTPUTS: dict[str, dict[str, tuple[str, tuple[str, ...]]]] = {
    "calibration": {"calibration": ("qa/calibration", ("calibration", "qa"))},
    "materials": {"material-library": ("material/library", ("pbr", "material", "library"))},
    "sky": {"sky": ("environment/sky", ("hdr", "sky", "nishita"))},
    "ground": {"ground": ("terrain/ground", ("terrain", "grass", "plaza")),
               "street": ("infrastructure/street", ("road", "sidewalk", "curb"))},
    "building": {"building": ("architecture/building", ("building", "facade", "roof"))},
    "furniture": {name: ("furniture/street", ("furniture", name)) for name in
                  ("bench", "street-lamp", "terrace-set", "bollard", "planter", "waste-bin")},
    "vegetation": {name: ("vegetation/tree", ("tree", "lod", name))
                   for name in ("plane-tree", "small-tree")},
}
BLENDER_LICENSE = {
    "id": "LicenseRef-terralyo-generated",
    "verified": True,
    "note": "Généré par un script Blender approuvé du projet (aucune source tierce, "
            "textures procédurales, ciel Nishita).",
}
RUNTIME_TYPES = {"model/gltf-binary", "image/vnd.radiance"}
EXTRA_TYPES = {"application/x-blender", "image/png"}


def _short(value: dict) -> str:
    return protocol.canonical_hash(value)[:8]


def blender_job(script: str, params: dict, *, only: list[str] | None = None) -> dict:
    """Job description (task inputs) with its deterministic catalogue refs."""
    registry.validate_params(script, params)
    keys = only or list(OUTPUTS[script])
    if script == "furniture":
        keys = list(dict.fromkeys(params["items"]))
    if script == "vegetation":
        keys = list(dict.fromkeys(params["species"]))
    cache_inputs = {"generator": registry.GENERATOR_ID,
                    "generator_version": registry.GENERATOR_VERSION,
                    "bundle_sha256": registry.APPROVED_BUNDLE_SHA256,
                    "blender": registry.BLENDER_VERSION, "script": script, "params": params}
    tag = _short(cache_inputs)
    refs = {key: f"{key}-{tag}@{registry.GENERATOR_VERSION}" for key in keys}
    return {"kind": "blender", "script": script, "params": params, "assets": refs,
            "cache_key": protocol.canonical_hash(cache_inputs), "cache_inputs": cache_inputs}


async def cached_assets(db: AsyncSession, tenant_id: str, job: dict) -> dict | None:
    """Every asset of the job already published with the same cache key -> wire result."""
    result = {}
    for key, ref in job["assets"].items():
        version = await catalogue.resolve(db, tenant_id, ref)
        if version is None or version.cache_key != job["cache_key"]:
            return None
        result[key] = {"asset_ref": ref, "sha256": version.sha256,
                       "report": (version.manifest or {}).get("report", {}), "reused": True}
    return result


def job_spec(task: Task) -> dict:
    """What a worker needs to run the task (no secrets, no code)."""
    job = (task.inputs or {}).get("job") or {}
    if job.get("kind") == "blender":
        return {"kind": "blender", "script": job["script"], "params": job["params"],
                "bundle_sha256": registry.APPROVED_BUNDLE_SHA256,
                "generator_version": registry.GENERATOR_VERSION,
                "blender_version": registry.BLENDER_VERSION,
                "timeout_s": task.timeout_seconds}
    if job.get("kind") in ("capture", "perf"):
        return {**job, "timeout_s": task.timeout_seconds}
    raise unprocessable("not_a_worker_job", task.handler)


async def store_upload(db: AsyncSession, data: bytes, media_type: str, sha256: str) -> dict:
    if hashlib.sha256(data).hexdigest() != sha256:
        raise unprocessable("hash_mismatch", "uploaded bytes do not match X-Content-SHA256")
    if media_type == "model/gltf-binary":
        try:
            parse_glb(data)
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            raise unprocessable("invalid_glb", str(exc)) from exc
    if media_type == "image/vnd.radiance" and not data.startswith(b"#?RADIANCE"):
        raise unprocessable("invalid_hdr", "not a Radiance HDR file")
    if media_type == "image/jpeg" and not data.startswith(b"\xff\xd8"):
        raise unprocessable("invalid_jpeg", "not a JPEG file")
    if media_type == "image/png" and not data.startswith(b"\x89PNG"):
        raise unprocessable("invalid_png", "not a PNG file")
    return await put_blob(db, data, media_type)


async def finalize_blender(factory: async_sessionmaker[AsyncSession], ctx: TaskContext,
                           report: dict, uploaded: dict[str, dict], *, seconds: float,
                           versions: dict, worker: str) -> TaskOutcome:
    """Publish the job's assets from uploaded blobs (name -> {sha256, size, media})."""
    job = ctx.inputs["job"]
    if versions.get("bundle_sha256") != registry.APPROVED_BUNDLE_SHA256:
        raise unprocessable("bundle_mismatch", "worker ran another script bundle")
    if versions.get("blender") != registry.BLENDER_VERSION:
        raise unprocessable("blender_mismatch", f"Blender {versions.get('blender')}")
    produced = (report or {}).get("assets") or {}
    published: dict[str, dict] = {}
    async with factory() as db:
        for key, ref in job["assets"].items():
            entry = produced.get(key)
            if entry is None:
                raise unprocessable("missing_asset", f"script did not produce {key}")
            files = entry.get("files") or {}
            runtime = uploaded.get(files.get("runtime", ""))
            if runtime is None or runtime["media_type"] not in RUNTIME_TYPES:
                raise unprocessable("missing_runtime_file", key)
            extras = []
            for role in ("source", "preview"):
                item = uploaded.get(files.get(role, ""))
                if item is not None and item["media_type"] in EXTRA_TYPES:
                    extras.append({**item, "role": role})
            category, tags = OUTPUTS[job["script"]].get(key, ("generated", (key,)))
            manifest = {"generator": job["cache_inputs"], "license": BLENDER_LICENSE,
                        "status": "validated", "report": {k: v for k, v in entry.items()
                                                          if k != "files"},
                        "build": {"seconds": seconds, "worker": worker, **versions}}
            if runtime["media_type"] == "model/gltf-binary":
                blob = await db.get(Blob, runtime["sha256"])
                manifest["bounds_m"] = glb_bounds(await read_blob_bytes(db, blob))
            version = await catalogue.publish_stored(
                db, ctx.tenant_id, asset_ref=ref, runtime=runtime, extra_files=extras,
                category=category, tags=list(tags), manifest=manifest,
                cache_key=job["cache_key"])
            published[key] = {"asset_ref": ref, "sha256": version.sha256,
                              "report": manifest["report"], "reused": False,
                              "preview_sha256": next((e["sha256"] for e in extras
                                                      if e["role"] == "preview"), None)}
    return TaskOutcome(result={"assets": published, "script": job["script"],
                               "compute_seconds": seconds, "worker": worker,
                               "blender": versions.get("blender"),
                               "bundle_sha256": versions.get("bundle_sha256"),
                               "external_cost": "0"})


# ------------------------------------------------------------ in-process path

async def blender_run(factory: async_sessionmaker[AsyncSession], ctx: TaskContext) -> TaskOutcome:
    """Local worker with the `blender` capability: run, store, publish."""
    from app.domain.worldfactory.blender import runner

    job = ctx.inputs["job"]

    async def progress(fraction: float, message: str) -> None:
        await report_progress(factory, ctx, fraction, message)

    with tempfile.TemporaryDirectory(prefix="wf-blender-") as tmp:
        try:
            result = await runner.run(job["script"], job["params"], Path(tmp),
                                      timeout_s=max(30, ctx.timeout_seconds - 10),
                                      on_progress=progress)
        except runner.BlenderError as exc:
            raise WFError(422 if not exc.retryable else 503, "blender_failed",
                          f"{exc} — {exc.log_tail[-600:]}") from exc
        uploaded = {}
        async with factory() as db:
            for name, output in result.outputs.items():
                data = output.path.read_bytes()
                uploaded[name] = {**await store_upload(db, data, output.media_type,
                                                       hashlib.sha256(data).hexdigest()),
                                  "name": name}
    return await finalize_blender(factory, ctx, result.report, uploaded, seconds=result.seconds,
                                  versions=result.versions, worker=ctx.worker_id)


async def catalogue_reuse(factory: async_sessionmaker[AsyncSession],
                          ctx: TaskContext) -> TaskOutcome:
    """Plan-time cache hit: confirm the versions still exist and return them."""
    started = time.perf_counter()
    job = ctx.inputs["job"]
    async with factory() as db:
        cached = await cached_assets(db, ctx.tenant_id, job)
    if cached is None:
        raise unprocessable("cache_miss", "catalogued versions changed since planning")
    return TaskOutcome(result={"assets": cached, "script": job["script"], "cache_hit": True,
                               "compute_seconds": 0, "external_cost": "0",
                               "duration_ms": round((time.perf_counter() - started) * 1000, 1)})


async def dependency_results(db: AsyncSession, ctx: TaskContext) -> dict[str, dict]:
    """Results of this task's dependencies, by step key."""
    task = await db.get(Task, ctx.task_id)
    if not task or not task.depends_on:
        return {}
    rows = (await db.execute(select(Task).where(Task.id.in_(task.depends_on)))).scalars().all()
    return {row.key: (row.result or {}) for row in rows}


HANDLERS = {"blender.run": blender_run, "catalogue.reuse": catalogue_reuse}
