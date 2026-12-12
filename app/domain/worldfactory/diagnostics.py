"""Diagnostic runs: real work that exercises the supervisor, the DAG and the gateway.

Disabled unless WF_DIAGNOSTICS=true (ops/E2E). A diagnostic run never touches
the scene: it commits no revision. DAG:

    cpu_a (iterated SHA-256, optionally silent) ─┐
                                                  ├─> model (gateway: local rules,
    cpu_b (iterated SHA-256, reports progress) ──┘          optional external call)

The CPU steps run in a spawned process (killed on cancel/timeout), save a
checkpoint (iteration + state) and resume from it after a crash: the final
digest equals an uninterrupted computation.
"""

import asyncio
import time

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.worldfactory import cpu, gateway, journal
from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.errors import conflict, not_found, unprocessable
from app.domain.worldfactory.runs import (
    TaskContext,
    TaskOutcome,
    add_run,
    report_progress,
    save_checkpoint,
)
from app.domain.worldfactory.tenancy import WFContext
from app.domain.worldfactory.worlds import get_branch

CHECKPOINT_EVERY_S = 10.0
SAMPLE_ENTITY = {"entity_id": "diag-building", "kind": "building",
                 "components": {"label": "Bâtiment test", "dimensions_m": [10, 12, 9],
                                "storeys": 3}}


async def diag_cpu(factory: async_sessionmaker[AsyncSession], ctx: TaskContext) -> TaskOutcome:
    spec = ctx.inputs["diag"]
    step = spec["steps"][ctx.key]
    total = int(step["iterations"])
    seed = f"{spec['seed']}:{ctx.key}"
    start, state = 0, None
    if ctx.checkpoint and ctx.checkpoint.get("seed") == seed:
        start, state = int(ctx.checkpoint["i"]), ctx.checkpoint["state"]
    last_checkpoint = time.monotonic()

    async def on_message(kind: str, payload: dict) -> None:
        nonlocal last_checkpoint
        await report_progress(factory, ctx, payload["fraction"],
                              f"SHA-256 itéré : {payload['i']:,}/{total:,}".replace(",", " "))
        if time.monotonic() - last_checkpoint >= spec.get("checkpoint_every_s",
                                                          CHECKPOINT_EVERY_S):
            await save_checkpoint(factory, ctx, {"seed": seed, "i": payload["i"],
                                                 "state": payload["state"]},
                                  label=f"itération {payload['i']}")
            last_checkpoint = time.monotonic()

    if not step["silent"]:
        await report_progress(factory, ctx, start / total if total else 0.0,
                              "reprise au checkpoint" if start else "démarrage")
    started = time.perf_counter()
    result = await cpu.run_in_process(
        cpu.sha_chain, (seed, total, start, state, bool(step["silent"]), 1.0), on_message)
    return TaskOutcome(result={
        "iterations": result["iterations"], "digest": result["digest"],
        "resumed_from": start, "silent": bool(step["silent"]), "process": "spawn",
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        "external_cost": "0",
    })


async def diag_model(factory: async_sessionmaker[AsyncSession], ctx: TaskContext) -> TaskOutcome:
    spec = ctx.inputs["diag"]
    local = await gateway.call(factory, ctx, "intent", gateway.ModelRequest(
        purpose="diagnostic.intent", provider="local-rules", model="intent-fr@1",
        payload={"prompt": "Enduit bleu", "entity": SAMPLE_ENTITY},
        reason="interprète local déterministe (vocabulaire fermé), coût API nul"))
    result = {"local": local}
    external = spec.get("external_call")
    if external:
        result["external"] = await gateway.call(factory, ctx, "external", gateway.ModelRequest(
            purpose="diagnostic.external", provider=external.get("provider", "mock-paid"),
            model=external.get("model", "synthetic-test"),
            payload={"mock": external.get("mock", "ok")},
            max_units={"input_uncached": 2000, "input_cached": 0, "output": 1000},
            reason="diagnostic du plafond de budget"))
    return TaskOutcome(result=result)


HANDLERS = {"diag.cpu": diag_cpu, "diag.model": diag_model}


async def create_diagnostic(db: AsyncSession, ctx: WFContext, world_id: str, branch_id: str,
                            body: dict) -> dict:
    settings = get_wf_settings()
    if not settings.diagnostics:
        raise not_found("route")
    seconds = body.get("seconds", 20)
    silent = body.get("silent", False)
    timeout = body.get("timeout_seconds")
    external = body.get("external_call")
    if not isinstance(seconds, (int, float)) or not 1 <= seconds <= 900:
        raise unprocessable("validation_error", "seconds must be between 1 and 900")
    if not isinstance(silent, bool):
        raise unprocessable("validation_error", "silent must be a boolean")
    if timeout is not None and (not isinstance(timeout, int) or not 1 <= timeout <= 3600):
        raise unprocessable("validation_error", "timeout_seconds must be 1..3600")
    if external is not None and (not isinstance(external, dict)
                                 or set(external) - {"provider", "model", "mock"}):
        raise unprocessable("validation_error", "external_call: provider/model/mock only")
    await get_branch(db, ctx, world_id, branch_id)
    branch = await journal.lock_branch(db, branch_id, ctx.tenant_id)
    if branch.active_mutation_run is not None:
        raise conflict("branch_busy", "a run is already modifying this branch",
                       {"run_id": branch.active_mutation_run})
    iterations = await asyncio.to_thread(cpu.calibrate, float(seconds))
    cpu_timeout = timeout or max(60, int(seconds * 4))
    spec = {"seed": body.get("seed", "diag"),
            "checkpoint_every_s": float(body.get("checkpoint_every_s", CHECKPOINT_EVERY_S)),
            "steps": {"cpu_a": {"iterations": iterations, "silent": silent},
                      "cpu_b": {"iterations": max(cpu.CHUNK, iterations // 3),
                                "silent": False}},
            "external_call": external}
    label = "silencieux" if silent else "avec progression"
    plan = [
        {"key": "cpu_a", "handler": "diag.cpu", "weight": 3, "timeout_seconds": cpu_timeout,
         "title": f"Calcul CPU A ({label}, ~{int(seconds)} s)"},
        {"key": "cpu_b", "handler": "diag.cpu", "weight": 1, "timeout_seconds": cpu_timeout,
         "title": "Calcul CPU B (parallèle)"},
        {"key": "model", "handler": "diag.model", "weight": 1, "depends_on": ["cpu_a", "cpu_b"],
         "timeout_seconds": 120,
         "title": "Passerelle modèle (local" + (", externe)" if external else ")")},
    ]
    run, _ = await add_run(db, branch, kind="diagnostic", plan=plan,
                           budget={"mode": "LOCAL_ONLY", "currency": "USD", "maximum": "0"},
                           inputs={"diag": spec})
    await db.flush()
    return {"run_id": run.id, "world_id": world_id, "branch_id": branch_id,
            "iterations": spec["steps"], "urls": {"run": f"/api/wf/v1/runs/{run.id}"}}
