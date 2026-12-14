"""World creation, listing and snapshots (tenant-scoped)."""

import random
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.worldfactory import journal, protocol
from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.errors import WFError, not_found, unprocessable
from app.domain.worldfactory.generators import gameplay, greybox
from app.domain.worldfactory.geo import aoi, geocode, sources
from app.domain.worldfactory.geo import handlers as geo_handlers
from app.domain.worldfactory.models import Branch, Revision, Run, World
from app.domain.worldfactory.runs import add_run
from app.domain.worldfactory.tenancy import WFContext

FIXTURE_PROVENANCE = {
    "mode": "synthetic_fixture",
    "generator": f"{greybox.GENERATOR_ID}@{greybox.GENERATOR_VERSION}",
    "photorealistic": False,
    "geographic_fidelity": "fictional",
    "note": "M1 : volumes procéduraux déterministes ; le prompt n'est pas encore interprété.",
}
INTERPRETED_PROVENANCE = {
    "mode": "interpreted_prompt",
    "generator": f"{greybox.GENERATOR_ID}@{greybox.GENERATOR_VERSION}",
    "photorealistic": False,
    "geographic_fidelity": "fictional",
    "note": ("M7 : le prompt est traduit en brief (paramètres du générateur de village) ; "
             "ce que le générateur ne sait pas faire est listé, jamais inventé."),
}


def world_wire(world: World, branch: Branch | None, last_run_id: str | None = None) -> dict:
    return {
        "world_id": world.id,
        "name": world.name,
        "input_mode": world.input_mode,
        "prompt": world.prompt,
        "brief": world.brief,
        "seed": world.seed,
        "aoi": world.aoi,
        "created_at": world.created_at.isoformat() if world.created_at else None,
        "branch": None if branch is None else {
            "branch_id": branch.id,
            "name": branch.name,
            "work_head": branch.work_head,
            "stable_head": branch.stable_head,
            "event_watermark": branch.last_event_seq,
            "active_run_id": branch.active_mutation_run,
            "last_run_id": last_run_id,
        },
    }


async def create_world(db: AsyncSession, ctx: WFContext, body: dict) -> dict:
    """Validate and stage world + main branch + root revision + run (caller commits)."""
    try:
        protocol.validate("create-world", body)
    except protocol.ProtocolError as exc:
        raise unprocessable("validation_error", str(exc)) from exc
    if body["mode"] == "transform":
        raise unprocessable("mode_not_available",
                            "transform mode (real place + prompt) arrives with milestone M7")
    budget = body["budget"]
    settings = get_wf_settings()
    model = body.get("model")
    if budget["mode"] != "LOCAL_ONLY" or model:
        _check_paid(body, budget, settings)
    count = (
        await db.execute(select(func.count()).select_from(World).where(
            World.tenant_id == ctx.tenant_id, World.soft_deleted_at.is_(None)))
    ).scalar_one()
    if count >= settings.max_worlds_per_tenant:
        raise WFError(429, "quota_exceeded", "world quota reached")
    active = (
        await db.execute(select(func.count()).select_from(Run).where(
            Run.tenant_id == ctx.tenant_id,
            Run.status.in_(("queued", "planning", "running", "pausing", "cancelling"))))
    ).scalar_one()
    if active >= settings.max_active_runs_per_tenant:
        raise WFError(429, "quota_exceeded", "an active run already exists")

    if body["mode"] == "address":
        return await _create_address_world(db, ctx, body, budget)

    prompt = body["prompt"].strip()
    seed = body.get("seed", random.SystemRandom().randrange(1, 2**31 - 1))
    name = (body.get("name") or prompt[:80]).strip() or "Monde sans titre"
    if body.get("interpret") or model:
        return await _create_interpreted_world(db, ctx, body, budget, prompt, seed, name, model)
    world = World(
        tenant_id=ctx.tenant_id, name=name, input_mode="prompt", prompt=prompt, seed=seed,
        created_by=ctx.user_id,
        brief={
            "interpreted": False,
            "summary": ("Bloc fictif de 100×100 m : terrain, rue, cinq bâtiments (greybox), "
                        "café avec porte, lanterne et fontaine jouables."),
            "dimensions_m": [100, 100],
            "limits": ["Prompt non interprété avant le jalon M7",
                       "Ni photoréaliste ni géographique (M5/M6)"],
        },
    )
    db.add(world)
    await db.flush()
    branch = Branch(tenant_id=ctx.tenant_id, world_id=world.id, name="main",
                    last_event_seq=0, next_revision_ordinal=0)
    db.add(branch)
    await db.flush()
    await journal.create_root_revision(db, branch, FIXTURE_PROVENANCE)
    plan = [*greybox.PLAN, gameplay.SETUP_STEP, gameplay.VALIDATE_STEP]
    run, _ = await add_run(db, branch, kind="create", plan=plan, budget=budget,
                           inputs={"seed": seed})
    await db.flush()  # committed by the caller with its idempotency record
    base = f"/api/wf/v1/worlds/{world.id}/branches/{branch.id}"
    return {
        "world_id": world.id,
        "branch_id": branch.id,
        "run_id": run.id,
        "urls": {"snapshot": f"{base}/snapshot", "events": f"{base}/events",
                 "run": f"/api/wf/v1/runs/{run.id}"},
    }


def _check_paid(body: dict, budget: dict, settings) -> None:
    """A paid model needs: the operator's llm-proxy, a capped mode, a model, and a
    positive cap the user chose, at most `run_budget_max` (M7)."""
    from app.domain.worldfactory.planner import proxy

    if body["mode"] != "prompt":
        raise unprocessable("budget_mode_unavailable", "paid models only interpret prompts (M7)")
    if not proxy.configured():
        raise unprocessable("budget_mode_unavailable",
                            "llm-proxy non configuré : LOCAL_ONLY uniquement")
    if budget["mode"] == "LOCAL_ONLY" or not body.get("model"):
        raise unprocessable("budget_mode_unavailable",
                            "un modèle payant exige un mode plafonné et un modèle")
    cap = Decimal(budget["maximum"])
    if budget["currency"] != "USD" or cap <= 0 or cap > Decimal(settings.run_budget_max):
        raise unprocessable("invalid_budget",
                            f"plafond par monde entre 0 et {settings.run_budget_max} USD")


async def _create_interpreted_world(db: AsyncSession, ctx: WFContext, body: dict, budget: dict,
                                    prompt: str, seed: int, name: str,
                                    model: str | None) -> dict:
    """M7: the prompt becomes a brief (agent.brief), then the approved village
    generator builds what the brief says; unsupported requests are listed."""
    from app.domain.worldfactory.planner.handlers import STEP as BRIEF_STEP

    world = World(
        tenant_id=ctx.tenant_id, name=name, input_mode="prompt", prompt=prompt, seed=seed,
        created_by=ctx.user_id,
        brief={"interpreted": False, "summary": "Interprétation du prompt en cours…",
               "dimensions_m": [100, 100], "limits": []},
    )
    db.add(world)
    await db.flush()
    branch = Branch(tenant_id=ctx.tenant_id, world_id=world.id, name="main",
                    last_event_seq=0, next_revision_ordinal=0)
    db.add(branch)
    await db.flush()
    await journal.create_root_revision(db, branch, INTERPRETED_PROVENANCE)
    steps = [{**BRIEF_STEP, "inputs": {"model": model} if model else {}}]
    previous = BRIEF_STEP["key"]
    for handler, title, weight in [*greybox.PLAN, gameplay.SETUP_STEP, gameplay.VALIDATE_STEP]:
        key = handler.split(".")[-1]
        steps.append({"key": key, "handler": handler, "title": title, "weight": weight,
                      "depends_on": [previous]})
        previous = key
    run, _ = await add_run(db, branch, kind="create", plan=steps, budget=budget,
                           inputs={"seed": seed})
    await db.flush()
    base = f"/api/wf/v1/worlds/{world.id}/branches/{branch.id}"
    return {
        "world_id": world.id, "branch_id": branch.id, "run_id": run.id,
        "urls": {"snapshot": f"{base}/snapshot", "events": f"{base}/events",
                 "run": f"/api/wf/v1/runs/{run.id}"},
    }


async def _create_address_world(db: AsyncSession, ctx: WFContext, body: dict,
                                budget: dict) -> dict:
    """Real place (M6): the point was chosen by the user among geocoded candidates
    (or typed by hand); the AOI is fixed now, the data is fetched by the run."""
    settings = get_wf_settings()
    location = body["location"]
    if location["source_id"] not in (geocode.SOURCE_ID, geocode.SQUARE_SOURCE_ID,
                                     sources.MANUAL_POINT):
        raise unprocessable("unknown_location_source",
                            f"source de localisation inconnue : {location['source_id']}")
    if not settings.geo_network:
        raise WFError(503, "geo_unavailable",
                      "accès aux données géographiques désactivé sur ce serveur",
                      {"retryable": False})
    try:
        area = aoi.compute(location["longitude"], location["latitude"], float(body["radius_m"]))
    except aoi.OutsideCoverage as exc:
        raise unprocessable("outside_coverage", str(exc)) from exc
    except ValueError as exc:
        raise unprocessable("invalid_radius", str(exc)) from exc
    area["location_source_id"] = location["source_id"]
    seed = body.get("seed", random.SystemRandom().randrange(1, 2**31 - 1))
    name = (body.get("name") or "").strip()[:200] or \
        f"Lieu réel {location['latitude']:.5f}, {location['longitude']:.5f}"
    world = World(
        tenant_id=ctx.tenant_id, name=name, input_mode="address", prompt=None, seed=seed,
        created_by=ctx.user_id, aoi=area,
        brief={
            "interpreted": False,
            "style": body.get("style") or "stylized",
            "summary": (f"Lieu réel : carré de {area['size_m']:g} m autour du point choisi "
                        f"(rayon {area['radius_m']:g} m + marge {area['margin_m']:g} m). "
                        "Relief, voies et bâtiments mesurés par l'IGN."),
            "dimensions_m": [area["size_m"], area["size_m"]],
            "limits": ["Volumes mesurés, façades et toits non observés (M6)",
                       "France métropolitaine uniquement",
                       "Ni photoréaliste ni intérieurs réels"],
        },
    )
    db.add(world)
    await db.flush()
    branch = Branch(tenant_id=ctx.tenant_id, world_id=world.id, name="main",
                    last_event_seq=0, next_revision_ordinal=0)
    db.add(branch)
    await db.flush()
    await journal.create_root_revision(db, branch, {
        "mode": "real_address", "generator": geo_handlers.GEN, "photorealistic": False,
        "geographic_fidelity": "measured", "status": "acquisition en cours", "aoi": area,
        "sources": [], "attribution": [],
    })
    run, _ = await add_run(db, branch, kind="create", plan=geo_handlers.plan(), budget=budget,
                           inputs={"seed": seed})
    await db.flush()
    base = f"/api/wf/v1/worlds/{world.id}/branches/{branch.id}"
    return {
        "world_id": world.id,
        "branch_id": branch.id,
        "run_id": run.id,
        "aoi": area,
        "urls": {"snapshot": f"{base}/snapshot", "events": f"{base}/events",
                 "run": f"/api/wf/v1/runs/{run.id}"},
    }


async def get_world(db: AsyncSession, ctx: WFContext, world_id: str) -> World:
    world = (
        await db.execute(select(World).where(
            World.id == world_id, World.tenant_id == ctx.tenant_id,
            World.soft_deleted_at.is_(None)))
    ).scalar_one_or_none()
    if world is None:
        raise not_found("world")
    return world


async def get_branch(db: AsyncSession, ctx: WFContext, world_id: str, branch_id: str) -> Branch:
    await get_world(db, ctx, world_id)
    branch = (
        await db.execute(select(Branch).where(
            Branch.id == branch_id, Branch.world_id == world_id,
            Branch.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if branch is None:
        raise not_found("branch")
    return branch


async def last_run_id(db: AsyncSession, branch: Branch | None) -> str | None:
    if branch is None:
        return None
    return (
        await db.execute(select(Run.id).where(Run.branch_id == branch.id)
                         .order_by(Run.created_at.desc()).limit(1))
    ).scalar_one_or_none()


async def main_branch(db: AsyncSession, world: World) -> Branch | None:
    return (
        await db.execute(select(Branch).where(Branch.world_id == world.id,
                                              Branch.name == "main"))
    ).scalar_one_or_none()


async def snapshot(db: AsyncSession, ctx: WFContext, world_id: str, branch_id: str,
                   revision_id: str | None = None) -> dict:
    """Consistent snapshot: head pointers and watermark come from one branch row
    (updated in the same transaction as every commit), revisions are immutable."""
    branch = await get_branch(db, ctx, world_id, branch_id)
    target = revision_id or branch.work_head
    revision = (
        await db.execute(select(Revision).where(
            Revision.id == target, Revision.branch_id == branch.id,
            Revision.tenant_id == ctx.tenant_id))
    ).scalar_one_or_none()
    if revision is None:
        raise not_found("revision")
    scene = journal.scene_from_manifest(
        revision.manifest, world_id=world_id, branch_id=branch.id, revision_id=revision.id,
        stable_revision_id=branch.stable_head, watermark=branch.last_event_seq)
    protocol.validate("snapshot", scene)
    return scene


async def list_revisions(db: AsyncSession, ctx: WFContext, world_id: str, branch_id: str,
                         *, before: int | None, limit: int) -> dict:
    branch = await get_branch(db, ctx, world_id, branch_id)
    query = select(Revision).where(Revision.branch_id == branch.id,
                                   Revision.tenant_id == ctx.tenant_id)
    if before is not None:
        query = query.where(Revision.ordinal < before)
    rows = (
        await db.execute(query.order_by(Revision.ordinal.desc()).limit(limit + 1))
    ).scalars().all()
    items = [
        {"revision_id": r.id, "parent_id": r.parent_id, "ordinal": r.ordinal,
         "reason": r.reason, "status": r.status, "playable": r.playable,
         "run_id": r.run_id, "task_id": r.task_id, "event_seq": r.event_seq,
         "entity_count": len(r.manifest["entities"]),
         "operation_count": len(r.operations), "manifest_hash": r.manifest_hash,
         "content_hash": protocol.canonical_hash({"entities": r.manifest["entities"],
                                                  "environment": r.manifest["environment"]}),
         "is_work_head": r.id == branch.work_head, "is_stable": r.id == branch.stable_head,
         "created_at": r.created_at.isoformat() if r.created_at else None}
        for r in rows[:limit]
    ]
    next_cursor = rows[limit - 1].ordinal if len(rows) > limit else None
    return {"items": items, "next_before": next_cursor}
