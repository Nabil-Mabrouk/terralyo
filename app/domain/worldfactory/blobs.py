"""Content-addressed blob store (CAS).

Two backends behind one interface: `db` (bytea; default while the project has
no data volume — survives redeploys and is visible from the worker) and `fs`
(once `project.data_volume` is enabled). Physical dedup by SHA-256 never
grants access: reads are authorized through BlobRef (tenant + world).
"""

import hashlib
import os
import re
import tempfile
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.errors import WFError, unprocessable
from app.domain.worldfactory.models import Blob, BlobRef

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ALLOWED_MEDIA_TYPES = {
    "model/gltf-binary",
    "image/png",
    "image/jpeg",
    "image/ktx2",
    "audio/ogg",
    "audio/wav",
    "audio/mpeg",
    "application/json",
    "image/x-bil",  # M6: raw float32 raster (LiDAR HD canopy heights)
    "image/vnd.radiance",  # M5: equirectangular sky (Radiance RGBE)
    "application/x-blender",  # M5: editable source of a generated asset
}


def _fs_path(root: Path, sha: str) -> Path:
    return root / sha[:2] / sha[2:4] / sha


def _write_fs(root: Path, sha: str, data: bytes) -> None:
    target = _fs_path(root, sha)
    if target.exists():
        if hashlib.sha256(target.read_bytes()).hexdigest() != sha:
            raise WFError(500, "blob_corrupt", "stored blob does not match its hash")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


async def put_blob(db: AsyncSession, data: bytes, media_type: str) -> dict:
    """Store bytes idempotently; returns the wire asset descriptor.

    Commits its own short transaction: a blob without any reference is an
    orphan collected later, never a revision pointing at missing content.
    """
    settings = get_wf_settings()
    if media_type not in ALLOWED_MEDIA_TYPES:
        raise unprocessable("media_type_not_allowed", media_type)
    if len(data) > settings.max_blob_bytes:
        raise unprocessable("blob_too_large", f"{len(data)} bytes")
    sha = hashlib.sha256(data).hexdigest()
    descriptor = {"sha256": sha, "size_bytes": len(data), "media_type": media_type}

    existing = await db.get(Blob, sha)
    if existing is not None:
        if existing.size_bytes != len(data):
            raise WFError(500, "blob_corrupt", "hash collision or corrupt record")
        return descriptor

    if settings.blob_storage == "fs":
        _write_fs(settings.blob_dir, sha, data)
        record = Blob(sha256=sha, size_bytes=len(data), media_type=media_type, storage="fs")
    else:
        record = Blob(sha256=sha, size_bytes=len(data), media_type=media_type,
                      storage="db", data=data)
    db.add(record)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()  # stored concurrently with identical content
    return descriptor


async def read_authorized_blob(db: AsyncSession, tenant_id: str, sha: str) -> tuple[Blob, bytes]:
    if not SHA256_RE.match(sha):
        raise WFError(404, "not_found", "blob not found")
    ref = (
        await db.execute(
            select(BlobRef.id).where(BlobRef.tenant_id == tenant_id, BlobRef.sha256 == sha).limit(1)
        )
    ).scalar_one_or_none()
    if ref is None:
        raise WFError(404, "not_found", "blob not found")
    blob = await db.get(Blob, sha)
    if blob is None:
        raise WFError(404, "not_found", "blob not found")
    return blob, await read_blob_bytes(db, blob)


async def read_blob_bytes(db: AsyncSession, blob: Blob) -> bytes:
    """Bytes of a stored blob, integrity-checked. No ACL: callers authorize."""
    if blob.storage == "db":
        data = blob.data or b""
    else:
        path = _fs_path(get_wf_settings().blob_dir, blob.sha256)
        if not path.exists():
            raise WFError(503, "blob_unavailable", "blob content unavailable")
        data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != blob.sha256:
        raise WFError(500, "blob_corrupt", "stored blob does not match its hash")
    return data


async def grant_world_blobs(db: AsyncSession, tenant_id: str, world_id: str,
                            hashes: set[str]) -> None:
    """Make blobs readable through this world (idempotent ACL rows)."""
    if not hashes:
        return
    existing = set((await db.execute(
        select(BlobRef.sha256).where(BlobRef.tenant_id == tenant_id, BlobRef.world_id == world_id,
                                     BlobRef.sha256.in_(hashes)))).scalars())
    for sha in sorted(hashes - existing):
        db.add(BlobRef(tenant_id=tenant_id, sha256=sha, world_id=world_id))
