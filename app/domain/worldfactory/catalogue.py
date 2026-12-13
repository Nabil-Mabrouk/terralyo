"""Asset catalogue: logical assets with immutable, content-addressed versions.

Reuse before create: generators look up `asset_id@version` first and only
build bytes on a miss (`ensure_generated`). A published version never
changes: publishing the same ref with other content is a 409, the caller must
bump the version. Bytes live once in the CAS (wf_blobs); several versions,
assets or worlds may point at the same blob.
"""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.worldfactory import protocol
from app.domain.worldfactory.blobs import put_blob
from app.domain.worldfactory.errors import WFError, conflict, unprocessable
from app.domain.worldfactory.generators.glb import glb_bounds
from app.domain.worldfactory.models import Asset, AssetVersion, Branch, Revision

REF_RE = re.compile(r"^(?P<asset_id>[a-z0-9][a-z0-9-]{0,118})@(?P<version>\d+\.\d+\.\d+)$")
GENERATED_LICENSE = {
    "id": "LicenseRef-terralyo-generated",
    "verified": True,
    "note": "Généré localement par un générateur procédural du projet ; aucune source tierce.",
}


def split_ref(asset_ref: str) -> tuple[str, str]:
    match = REF_RE.match(asset_ref)
    if match is None:
        raise unprocessable("invalid_asset_ref", asset_ref)
    return match["asset_id"], match["version"]


def descriptor(version: AssetVersion) -> dict:
    """Wire asset descriptor bound into revisions (asset.bind)."""
    return {"sha256": version.sha256, "size_bytes": version.size_bytes,
            "media_type": version.media_type}


@dataclass(frozen=True)
class Resolved:
    version: AssetVersion
    reused: bool  # True: cache hit, no bytes were built


async def resolve(db: AsyncSession, tenant_id: str, asset_ref: str) -> AssetVersion | None:
    asset_id, version = split_ref(asset_ref)
    return (
        await db.execute(
            select(AssetVersion)
            .join(Asset, Asset.id == AssetVersion.asset_pk)
            .where(Asset.tenant_id == tenant_id, Asset.asset_id == asset_id,
                   AssetVersion.version == version)
        )
    ).scalar_one_or_none()


async def _get_or_create_asset(db: AsyncSession, tenant_id: str, asset_id: str,
                               category: str, tags: list[str]) -> Asset:
    query = select(Asset).where(Asset.tenant_id == tenant_id, Asset.asset_id == asset_id)
    asset = (await db.execute(query)).scalar_one_or_none()
    if asset is not None:
        return asset
    asset = Asset(tenant_id=tenant_id, asset_id=asset_id, category=category, tags=tags)
    db.add(asset)
    try:
        await db.commit()
    except IntegrityError:  # created concurrently
        await db.rollback()
        asset = (await db.execute(query)).scalar_one()
    return asset


async def publish(db: AsyncSession, tenant_id: str, *, asset_ref: str, data: bytes,
                  media_type: str, category: str, tags: list[str], manifest: dict,
                  cache_key: str | None = None) -> AssetVersion:
    """Publish an immutable version (idempotent for identical content). Commits."""
    asset_id, version = split_ref(asset_ref)
    sha = hashlib.sha256(data).hexdigest()
    full_manifest = {
        **manifest,
        "asset_id": asset_id,
        "version": version,
        "category": category,
        "tags": sorted(tags),
        "files": [{"role": "runtime", "sha256": sha, "size_bytes": len(data),
                   "media_type": media_type}],
    }
    manifest_hash = protocol.canonical_hash(full_manifest)

    existing = await resolve(db, tenant_id, asset_ref)
    if existing is not None:
        return _same_or_conflict(existing, asset_ref, sha, manifest_hash)

    await put_blob(db, data, media_type)  # CAS: stored once whatever the asset
    asset = await _get_or_create_asset(db, tenant_id, asset_id, category, sorted(tags))
    record = AssetVersion(tenant_id=tenant_id, asset_pk=asset.id, version=version,
                          manifest=full_manifest, manifest_hash=manifest_hash, sha256=sha,
                          media_type=media_type, size_bytes=len(data), cache_key=cache_key,
                          status="validated")
    db.add(record)
    try:
        await db.commit()
    except IntegrityError:  # same version published concurrently
        await db.rollback()
        existing = await resolve(db, tenant_id, asset_ref)
        if existing is None:
            raise
        return _same_or_conflict(existing, asset_ref, sha, manifest_hash)
    return record


async def publish_stored(db: AsyncSession, tenant_id: str, *, asset_ref: str, runtime: dict,
                         extra_files: list[dict], category: str, tags: list[str],
                         manifest: dict, cache_key: str) -> AssetVersion:
    """Publish a version whose bytes are already in the CAS (uploaded by a worker).

    `runtime` / `extra_files`: {"sha256", "size_bytes", "media_type"[, "role"]}.
    Every blob must exist; the manifest lists the runtime file first, then the
    editable source and the preview. Idempotent like `publish`. Commits.
    """
    from app.domain.worldfactory.models import Blob

    asset_id, version = split_ref(asset_ref)
    for item in [runtime, *extra_files]:
        blob = await db.get(Blob, item["sha256"])
        if blob is None or blob.size_bytes != item["size_bytes"]:
            raise unprocessable("blob_missing", f"{asset_ref}: {item['sha256'][:12]} not stored")
    files = [{"role": "runtime", "sha256": runtime["sha256"], "size_bytes": runtime["size_bytes"],
              "media_type": runtime["media_type"]}]
    files += [{"role": f["role"], "sha256": f["sha256"], "size_bytes": f["size_bytes"],
               "media_type": f["media_type"]} for f in extra_files]
    full_manifest = {**manifest, "asset_id": asset_id, "version": version, "category": category,
                     "tags": sorted(tags), "files": files}
    manifest_hash = protocol.canonical_hash(full_manifest)
    existing = await resolve(db, tenant_id, asset_ref)
    if existing is not None:
        if existing.cache_key != cache_key:
            raise conflict("version_immutable",
                           f"generator inputs changed for {asset_ref}; bump the version",
                           {"asset_ref": asset_ref})
        return existing  # same inputs: the first published result stays the version
    asset = await _get_or_create_asset(db, tenant_id, asset_id, category, sorted(tags))
    record = AssetVersion(tenant_id=tenant_id, asset_pk=asset.id, version=version,
                          manifest=full_manifest, manifest_hash=manifest_hash,
                          sha256=runtime["sha256"], media_type=runtime["media_type"],
                          size_bytes=runtime["size_bytes"], cache_key=cache_key,
                          status="validated")
    db.add(record)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = await resolve(db, tenant_id, asset_ref)
        if existing is None:
            raise
        return existing
    return record


def _same_or_conflict(existing: AssetVersion, asset_ref: str, sha: str,
                      manifest_hash: str) -> AssetVersion:
    if existing.sha256 == sha and existing.manifest_hash == manifest_hash:
        return existing
    raise conflict("version_immutable",
                   f"{asset_ref} is already published with other content; bump the version",
                   {"asset_ref": asset_ref, "published_sha256": existing.sha256,
                    "proposed_sha256": sha})


async def ensure_generated(db: AsyncSession, tenant_id: str, *, asset_ref: str,
                           build: Callable[[], bytes], validate: Callable[[bytes], object],
                           media_type: str, category: str, tags: list[str],
                           cache_inputs: dict) -> Resolved:
    """Reuse the catalogued version if its cache key matches, else build + publish."""
    cache_key = protocol.canonical_hash(cache_inputs)
    existing = await resolve(db, tenant_id, asset_ref)
    if existing is not None:
        if existing.cache_key != cache_key:
            raise conflict("version_immutable",
                           f"generator inputs changed for {asset_ref}; bump the version",
                           {"asset_ref": asset_ref})
        return Resolved(existing, reused=True)
    data = build()
    validate(data)
    manifest = {"generator": cache_inputs, "license": GENERATED_LICENSE, "status": "validated"}
    if media_type == "model/gltf-binary":
        manifest["bounds_m"] = glb_bounds(data)
    version = await publish(
        db, tenant_id, asset_ref=asset_ref, data=data, media_type=media_type,
        category=category, tags=tags, cache_key=cache_key, manifest=manifest)
    return Resolved(version, reused=False)


# ------------------------------------------------------------------- reading

def version_wire(asset: Asset, version: AssetVersion, usage: dict | None = None) -> dict:
    wire = {
        "asset_ref": f"{asset.asset_id}@{version.version}",
        "asset_id": asset.asset_id,
        "version": version.version,
        "category": asset.category,
        "tags": asset.tags,
        "status": version.status,
        "manifest_sha256": version.manifest_hash,
        "asset": descriptor(version),
        "created_at": version.created_at.isoformat() if version.created_at else None,
    }
    if usage is not None:
        wire["usage"] = usage
    return wire


async def usage_by_ref(db: AsyncSession, tenant_id: str) -> dict[str, dict]:
    """Reuse metrics from every branch work head: distinct worlds and instances."""
    heads = (
        await db.execute(
            select(Branch.world_id, Revision.manifest)
            .join(Revision, Revision.id == Branch.work_head)
            .where(Branch.tenant_id == tenant_id)
        )
    ).all()
    usage: dict[str, dict] = {}
    for world_id, manifest in heads:
        for entity in manifest.get("entities", []):
            refs = [entity["asset_ref"]]
            audio = (entity.get("components") or {}).get("audio")
            if isinstance(audio, dict) and isinstance(audio.get("asset_ref"), str):
                refs.append(audio["asset_ref"])
            for ref in refs:
                item = usage.setdefault(ref, {"worlds": set(), "instances": 0})
                item["worlds"].add(world_id)
                item["instances"] += 1
    return {ref: {"worlds": len(v["worlds"]), "instances": v["instances"]}
            for ref, v in usage.items()}


async def list_versions(db: AsyncSession, tenant_id: str, *, query: str | None,
                        category: str | None, cursor: str | None, limit: int) -> dict:
    stmt = (
        select(Asset, AssetVersion)
        .join(AssetVersion, AssetVersion.asset_pk == Asset.id)
        .where(Asset.tenant_id == tenant_id)
    )
    if query:
        needle = f"%{query.lower()[:100]}%"
        stmt = stmt.where(or_(func.lower(Asset.asset_id).like(needle),
                              func.lower(Asset.category).like(needle),
                              func.lower(cast(Asset.tags, String)).like(needle)))
    if category:
        stmt = stmt.where(Asset.category.like(f"{category[:100]}%"))
    if cursor:
        stmt = stmt.where(AssetVersion.id > cursor)
    rows = (await db.execute(stmt.order_by(AssetVersion.id).limit(limit + 1))).all()
    usage = await usage_by_ref(db, tenant_id)
    items = [version_wire(a, v, usage.get(f"{a.asset_id}@{v.version}",
                                          {"worlds": 0, "instances": 0}))
             for a, v in rows[:limit]]
    return {"items": items, "next_cursor": rows[limit - 1][1].id if len(rows) > limit else None}


async def get_version(db: AsyncSession, tenant_id: str, asset_id: str, version: str) -> dict:
    row = (
        await db.execute(
            select(Asset, AssetVersion)
            .join(AssetVersion, AssetVersion.asset_pk == Asset.id)
            .where(Asset.tenant_id == tenant_id, Asset.asset_id == asset_id,
                   AssetVersion.version == version)
        )
    ).first()
    if row is None:
        raise WFError(404, "not_found", "asset version not found")
    asset, record = row
    return {**version_wire(asset, record), "manifest": record.manifest}


async def lockfile(db: AsyncSession, tenant_id: str, revision: Revision) -> dict:
    """Exact pinning of a revision: asset_ref -> blob + catalogue manifest hash."""
    references = {}
    for ref, asset in sorted(revision.manifest.get("assets", {}).items()):
        version = await resolve(db, tenant_id, ref) if REF_RE.match(ref) else None
        references[ref] = {**asset,
                           "manifest_sha256": version.manifest_hash if version else None}
    return {"revision_id": revision.id, "manifest_hash": revision.manifest_hash,
            "references": references}
