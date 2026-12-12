"""Durable per-branch journal and commit coordinator.

All functions run inside the caller's transaction and lock the branch row
first (SELECT ... FOR UPDATE on PostgreSQL), so a revision, its event and the
branch pointers are committed atomically and sequences stay contiguous.
"""

from datetime import timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.worldfactory import protocol
from app.domain.worldfactory.errors import WFError, conflict, unprocessable
from app.domain.worldfactory.models import Branch, BlobRef, Event, Revision, new_id, utcnow

EMPTY_MANIFEST: dict[str, Any] = {
    "entities": [],
    "assets": {},
    "environment": {},
    "playable": False,
    "provenance": {},
}


def scene_from_manifest(manifest: dict, *, world_id: str, branch_id: str, revision_id: str,
                        stable_revision_id: str | None, watermark: int) -> dict:
    return {
        "schema_version": 1,
        "world_id": world_id,
        "branch_id": branch_id,
        "revision_id": revision_id,
        "stable_revision_id": stable_revision_id,
        "event_watermark": watermark,
        "entities": manifest["entities"],
        "assets": manifest["assets"],
        "environment": manifest["environment"],
        "playable": manifest["playable"],
        "provenance": manifest["provenance"],
    }


def manifest_from_scene(scene: dict) -> dict:
    return {key: scene[key] for key in EMPTY_MANIFEST}


async def lock_branch(db: AsyncSession, branch_id: str, tenant_id: str) -> Branch:
    # The chassis session has autoflush=False: flush first, otherwise the
    # populate_existing re-read below would discard an unflushed sequence
    # increment of this same transaction (two events -> one sequence number).
    await db.flush()
    if db.bind.dialect.name == "sqlite":
        # SQLite (local dev/tests) ignores FOR UPDATE. A no-op write takes the
        # database write lock now (other writers wait), so the read below is
        # fresh and sequences stay contiguous with concurrent supervisor and
        # executors. PostgreSQL relies on the row lock instead.
        await db.execute(
            update(Branch).where(Branch.id == branch_id)
            .values(last_event_seq=Branch.last_event_seq)
            .execution_options(synchronize_session=False))
    branch = (
        await db.execute(
            select(Branch)
            .where(Branch.id == branch_id, Branch.tenant_id == tenant_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if branch is None:
        raise WFError(404, "not_found", "branch not found")
    return branch


def event_wire(event: Event) -> dict:
    occurred = event.occurred_at
    if occurred.tzinfo is None:  # SQLite returns naive datetimes
        occurred = occurred.replace(tzinfo=timezone.utc)
    return {
        "schema_version": event.schema_version,
        "event_id": event.id,
        "world_id": event.world_id,
        "branch_id": event.branch_id,
        "sequence": event.seq,
        "occurred_at": occurred.isoformat().replace("+00:00", "Z"),
        "type": event.type,
        "run_id": event.run_id,
        "task_id": event.task_id,
        "payload": event.payload,
    }


async def append_event(db: AsyncSession, branch: Branch, type_: str, payload: dict, *,
                       run_id: str | None = None, task_id: str | None = None) -> Event:
    """Allocate the next contiguous sequence on a LOCKED branch and persist."""
    branch.last_event_seq += 1
    event = Event(
        id=new_id(),
        tenant_id=branch.tenant_id,
        world_id=branch.world_id,
        branch_id=branch.id,
        seq=branch.last_event_seq,
        type=type_,
        schema_version=1,
        run_id=run_id,
        task_id=task_id,
        payload=payload,
        occurred_at=utcnow(),
    )
    protocol.validate("event", event_wire(event))
    db.add(event)
    return event


async def create_root_revision(db: AsyncSession, branch: Branch, provenance: dict) -> Revision:
    manifest = {**EMPTY_MANIFEST, "provenance": provenance}
    revision = Revision(
        id=new_id(),
        tenant_id=branch.tenant_id,
        branch_id=branch.id,
        parent_id=None,
        ordinal=0,
        manifest=manifest,
        manifest_hash=protocol.canonical_hash(manifest),
        operations=[],
        patch_hash=protocol.canonical_hash([]),
        reason="Empty world",
        status="preview",
        playable=False,
    )
    db.add(revision)
    branch.work_head = revision.id
    branch.next_revision_ordinal = 1
    return revision


async def load_revision(db: AsyncSession, tenant_id: str, revision_id: str) -> Revision:
    revision = (
        await db.execute(
            select(Revision).where(Revision.id == revision_id, Revision.tenant_id == tenant_id)
        )
    ).scalar_one_or_none()
    if revision is None:
        raise WFError(404, "not_found", "revision not found")
    return revision


async def commit_revision(
    db: AsyncSession,
    branch: Branch,
    *,
    base_revision: str,
    operations: list[dict],
    reason: str,
    playable: bool,
    run_id: str | None = None,
    task_id: str | None = None,
    impact: dict | None = None,
) -> tuple[Revision, Event]:
    """Compare-and-swap commit of a new work head on a LOCKED branch."""
    if branch.work_head != base_revision:
        raise conflict(
            "stale_base",
            "base revision is not the current work head",
            {"base_revision": base_revision, "work_head": branch.work_head},
        )
    if not operations:
        raise unprocessable("empty_patch", "a revision needs at least one operation")
    base = await load_revision(db, branch.tenant_id, base_revision)
    base_scene = scene_from_manifest(
        base.manifest, world_id=branch.world_id, branch_id=branch.id,
        revision_id=base.id, stable_revision_id=branch.stable_head, watermark=0,
    )
    try:
        new_scene = protocol.apply_operations(base_scene, operations)
    except protocol.ResyncRequired as exc:
        raise unprocessable("invalid_patch", str(exc)) from exc
    new_scene["playable"] = playable
    manifest = manifest_from_scene(new_scene)

    revision_id = new_id()
    payload: dict[str, Any] = {
        "base_revision": base_revision,
        "revision_id": revision_id,
        "stable_revision_id": branch.stable_head,
        "operations": operations,
        "reason": reason,
        "playable": playable,
    }
    if impact is not None:
        payload["impact"] = impact
    event = await append_event(db, branch, "revision.committed", payload,
                               run_id=run_id, task_id=task_id)
    revision = Revision(
        id=revision_id,
        tenant_id=branch.tenant_id,
        branch_id=branch.id,
        parent_id=base_revision,
        ordinal=branch.next_revision_ordinal,
        manifest=manifest,
        manifest_hash=protocol.canonical_hash(manifest),
        operations=operations,
        patch_hash=protocol.canonical_hash(operations),
        reason=reason,
        status="preview",
        playable=playable,
        run_id=run_id,
        task_id=task_id,
        event_seq=event.seq,
    )
    db.add(revision)
    branch.next_revision_ordinal += 1
    branch.work_head = revision_id

    # ACL: the world now references every bound blob.
    hashes = {asset["sha256"] for asset in manifest["assets"].values()}
    if hashes:
        existing = set(
            (
                await db.execute(
                    select(BlobRef.sha256).where(
                        BlobRef.tenant_id == branch.tenant_id,
                        BlobRef.world_id == branch.world_id,
                        BlobRef.sha256.in_(hashes),
                    )
                )
            ).scalars()
        )
        for sha in sorted(hashes - existing):
            db.add(BlobRef(tenant_id=branch.tenant_id, sha256=sha, world_id=branch.world_id))
    return revision, event


async def promote_stable(db: AsyncSession, branch: Branch, revision_id: str, *,
                         run_id: str | None = None, task_id: str | None = None) -> Event:
    """Move stable_head to the current playable work head after gates passed.

    The wire payload is strict ({revision_id}): gate evidence is reported by
    the validation task's own task.completed event, emitted before this one.
    """
    if branch.work_head != revision_id:
        raise conflict("stale_base", "only the current work head can become stable")
    revision = await load_revision(db, branch.tenant_id, revision_id)
    if not revision.playable:
        raise unprocessable("not_playable", "revision is not playable")
    revision.status = "validated"
    branch.stable_head = revision_id
    return await append_event(db, branch, "revision.stable", {"revision_id": revision_id},
                              run_id=run_id, task_id=task_id)
