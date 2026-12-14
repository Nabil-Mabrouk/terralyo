"""Approved task handlers (deterministic, no model call, no shell).

A handler stages content-addressed blobs (idempotent) and returns typed
operations; runs.complete_task commits them atomically with the task result.
"""

import time

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.worldfactory import catalogue, diagnostics, enrich, jobs, play, qa
from app.domain.worldfactory.edits import edit_apply
from app.domain.worldfactory.generators import greybox
from app.domain.worldfactory.generators.glb import parse_glb
from app.domain.worldfactory.geo import handlers as geo_handlers
from app.domain.worldfactory.planner import handlers as planner_handlers
from app.domain.worldfactory.planner.brief import brief_params
from app.domain.worldfactory.runs import Handler, TaskContext, TaskOutcome


def _greybox_handler(stage_name: str) -> Handler:
    stage_fn = greybox.STAGES[stage_name]

    async def handle(factory: async_sessionmaker[AsyncSession], ctx: TaskContext) -> TaskOutcome:
        started = time.perf_counter()
        binds = []
        reuse = {"reused": [], "created": []}
        async with factory() as db:
            params = await brief_params(db, ctx)
            stage = stage_fn(ctx.seed, params)
            for spec in stage.assets:
                # Reuse before create: the catalogue answers by cache key, the
                # GLB is only built (and structurally validated) on a miss.
                resolved = await catalogue.ensure_generated(
                    db, ctx.tenant_id, asset_ref=spec.asset_ref, build=spec.build,
                    validate=parse_glb, media_type=spec.media_type, category=spec.category,
                    tags=list(spec.tags), cache_inputs=spec.cache_inputs)
                reuse["reused" if resolved.reused else "created"].append(spec.asset_ref)
                binds.append({"op": "asset.bind", "asset_ref": spec.asset_ref,
                              "asset": catalogue.descriptor(resolved.version)})
        instances = sum(1 for op in stage.operations if op["op"] == "entity.upsert")
        return TaskOutcome(
            operations=binds + stage.operations,
            reason=stage.reason,
            playable=False,
            impact={"entities": stage.entity_ids, "aabb": stage.aabb,
                    "chunks": [greybox.CHUNK]},
            result={
                "generator": f"{greybox.GENERATOR_ID}@{greybox.GENERATOR_VERSION}",
                "seed": ctx.seed,
                **({"params": params} if params else {}),
                "assets": [{"asset_ref": b["asset_ref"], **b["asset"]} for b in binds],
                "catalogue": {**reuse, "instances": instances},
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                "external_cost": "0",
            },
        )

    return handle


HANDLERS: dict[str, Handler] = {name: _greybox_handler(name) for name in greybox.STAGES}
HANDLERS["edit.apply"] = edit_apply
HANDLERS.update(diagnostics.HANDLERS)
HANDLERS.update(planner_handlers.HANDLERS)
HANDLERS.update(play.HANDLERS)
HANDLERS.update(jobs.HANDLERS)
HANDLERS.update(enrich.HANDLERS)
HANDLERS.update(qa.HANDLERS)
HANDLERS.update(geo_handlers.HANDLERS)
