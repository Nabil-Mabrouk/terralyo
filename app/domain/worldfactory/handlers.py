"""Approved task handlers (deterministic, no model call, no shell).

A handler stages content-addressed blobs (idempotent) and returns typed
operations; runs.complete_task commits them atomically with the task result.
"""

import time

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.worldfactory.blobs import put_blob
from app.domain.worldfactory.generators import greybox
from app.domain.worldfactory.generators.glb import parse_glb
from app.domain.worldfactory.runs import Handler, TaskContext, TaskOutcome


def _greybox_handler(stage_name: str) -> Handler:
    stage_fn = greybox.STAGES[stage_name]

    async def handle(factory: async_sessionmaker[AsyncSession], ctx: TaskContext) -> TaskOutcome:
        started = time.perf_counter()
        stage = stage_fn(ctx.seed)
        binds = []
        async with factory() as db:
            for spec in stage.assets:
                parse_glb(spec.data)  # structural validation before storage
                descriptor = await put_blob(db, spec.data, spec.media_type)
                binds.append({"op": "asset.bind", "asset_ref": spec.asset_ref,
                              "asset": descriptor})
        triangles = 0
        for spec in stage.assets:
            document = parse_glb(spec.data)
            for primitive in document["meshes"][0]["primitives"]:
                triangles += document["accessors"][primitive["indices"]]["count"] // 3
        return TaskOutcome(
            operations=binds + stage.operations,
            reason=stage.reason,
            playable=False,
            impact={"entities": stage.entity_ids, "aabb": stage.aabb,
                    "chunks": [greybox.CHUNK]},
            result={
                "generator": f"{greybox.GENERATOR_ID}@{greybox.GENERATOR_VERSION}",
                "seed": ctx.seed,
                "assets": [{"asset_ref": b["asset_ref"], **b["asset"]} for b in binds],
                "triangles": triangles,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                "external_cost": "0",
            },
        )

    return handle


HANDLERS: dict[str, Handler] = {name: _greybox_handler(name) for name in greybox.STAGES}
