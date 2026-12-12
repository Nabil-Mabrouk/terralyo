"""History operations: rollback (a NEW commit, history is never rewritten) and fork.

Rollback diffs the current work head against the target revision and commits
the operations that restore it: the resulting content (entities +
environment) hashes exactly like the target. Asset bindings are append-only
(immutable refs), so the asset map may keep extra pinned refs — they are not
part of the content hash.

Fork copies a revision's materialized manifest into a new world (root
revision, ordinal 0). Blobs are shared by hash; only references are added.
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.worldfactory import journal, protocol
from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.errors import WFError, conflict, unprocessable
from app.domain.worldfactory.models import Branch, BlobRef, Revision, World, new_id
from app.domain.worldfactory.tenancy import WFContext
from app.domain.worldfactory.worlds import get_branch, get_world, world_wire


def content_hash(manifest: dict) -> str:
    return protocol.canonical_hash({"entities": manifest["entities"],
                                    "environment": manifest["environment"]})


def _depth(entities: dict[str, dict], entity_id: str) -> int:
    depth, parent = 0, entities[entity_id]["parent_id"]
    while parent is not None and parent in entities:
        depth, parent = depth + 1, entities[parent]["parent_id"]
    return depth


def diff_operations(current: dict, target: dict) -> list[dict]:
    """Operations turning `current` into `target` (both manifests)."""
    ops: list[dict] = []
    for ref, asset in sorted(target["assets"].items()):
        if ref not in current["assets"]:
            ops.append({"op": "asset.bind", "asset_ref": ref, "asset": asset})
        elif current["assets"][ref] != asset:
            raise unprocessable("asset_ref_mismatch", f"{ref} is bound to other content")
    if current["environment"] != target["environment"]:
        ops.append({"op": "environment.set", "environment": target["environment"]})
    cur = {e["entity_id"]: e for e in current["entities"]}
    tgt = {e["entity_id"]: e for e in target["entities"]}
    removed = sorted((e for e in cur if e not in tgt), key=lambda e: -_depth(cur, e))
    ops.extend({"op": "entity.remove", "entity_id": e} for e in removed)
    changed = [e for e in tgt if cur.get(e) != tgt[e]]
    ops.extend({"op": "entity.upsert", "entity": tgt[e]}
               for e in sorted(changed, key=lambda e: _depth(tgt, e)))
    return ops


async def rollback(db: AsyncSession, ctx: WFContext, world_id: str, branch_id: str,
                   body: dict) -> dict:
    base_id, target_id = body.get("base_revision"), body.get("target_revision")
    if not isinstance(base_id, str) or not isinstance(target_id, str):
        raise unprocessable("validation_error", "base_revision and target_revision required")
    await get_branch(db, ctx, world_id, branch_id)
    branch = await journal.lock_branch(db, branch_id, ctx.tenant_id)
    if branch.work_head != base_id:
        raise conflict("stale_base", "base revision is not the current work head",
                       {"base_revision": base_id, "work_head": branch.work_head})
    if branch.active_mutation_run is not None:
        raise conflict("branch_busy", "a run is already modifying this branch",
                       {"run_id": branch.active_mutation_run})
    target = await journal.load_revision(db, ctx.tenant_id, target_id)
    if target.branch_id != branch.id:
        raise WFError(404, "not_found", "revision not found")
    base = await journal.load_revision(db, ctx.tenant_id, base_id)
    operations = diff_operations(base.manifest, target.manifest)
    if not operations:
        raise unprocessable("nothing_to_rollback", "the work head already has this content")
    revision, _ = await journal.commit_revision(
        db, branch, base_revision=base_id, operations=operations,
        reason=f"Retour au contenu de la révision {target.ordinal}",
        playable=target.playable,
        impact={"rollback_to": target.id, "rollback_ordinal": target.ordinal,
                "content_hash": content_hash(target.manifest)})
    await db.flush()
    return {"revision_id": revision.id, "ordinal": revision.ordinal,
            "target_revision": target.id, "content_hash": content_hash(revision.manifest),
            "target_content_hash": content_hash(target.manifest),
            "operation_count": len(operations)}


async def fork(db: AsyncSession, ctx: WFContext, world_id: str, branch_id: str,
               body: dict) -> dict:
    revision_id, name = body.get("revision_id"), body.get("name")
    if not isinstance(revision_id, str) or not isinstance(name, str) or not name.strip():
        raise unprocessable("validation_error", "revision_id and name required")
    source_world = await get_world(db, ctx, world_id)
    branch = await get_branch(db, ctx, world_id, branch_id)
    source = await journal.load_revision(db, ctx.tenant_id, revision_id)
    if source.branch_id != branch.id:
        raise WFError(404, "not_found", "revision not found")
    count = (
        await db.execute(select(func.count()).select_from(World).where(
            World.tenant_id == ctx.tenant_id, World.soft_deleted_at.is_(None)))
    ).scalar_one()
    if count >= get_wf_settings().max_worlds_per_tenant:
        raise WFError(429, "quota_exceeded", "world quota reached")

    world = World(
        tenant_id=ctx.tenant_id, name=name.strip()[:200], input_mode="fork",
        prompt=source_world.prompt, seed=source_world.seed, created_by=ctx.user_id,
        brief={**(source_world.brief or {}),
               "forked_from": {"world_id": source_world.id, "branch_id": branch.id,
                               "revision_id": source.id, "ordinal": source.ordinal}},
    )
    db.add(world)
    await db.flush()
    new_branch = Branch(tenant_id=ctx.tenant_id, world_id=world.id, name="main",
                        last_event_seq=0, next_revision_ordinal=1)
    db.add(new_branch)
    await db.flush()
    root = Revision(
        id=new_id(), tenant_id=ctx.tenant_id, branch_id=new_branch.id, parent_id=None,
        ordinal=0, manifest=source.manifest, manifest_hash=source.manifest_hash,
        operations=[], patch_hash=protocol.canonical_hash([]),
        reason=f"Copie de « {source_world.name} », révision {source.ordinal}",
        status="preview", playable=source.playable)
    db.add(root)
    new_branch.work_head = root.id
    for sha in sorted({a["sha256"] for a in source.manifest["assets"].values()}):
        db.add(BlobRef(tenant_id=ctx.tenant_id, sha256=sha, world_id=world.id))
    await db.flush()
    return world_wire(world, new_branch)
