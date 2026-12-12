"""Entrypoint du service `worker` (docker-compose `worker: command`, Chap X).

Boucle planifiée minimale : rattrapage au boot, puis répète `run_cycle()` à
intervalle fixe jusqu'à SIGTERM/SIGINT. Le contenu métier du cycle vit dans
`app.domain.worker_cycle` — ce fichier ne fait QUE la mécanique (audit,
arrêt propre, cadence), jamais de logique métier.

`docker compose up -d --build` redémarre CE service à chaque déploiement
(push), pas seulement ceux qui le touchent (Chap 26 §pipeline) — d'où le
soin apporté à l'arrêt propre plutôt qu'à compter sur `stop_grace_period`
seul.

Worker utilisé comme file de jobs (demande wavora C3, 2026-11-29) : avec un
intervalle court (WORKER_INTERVAL_SECONDS≈10), un audit par cycle ferait
~8 600 lignes `WorkerRun` par jour. Deux règles :
- un cycle qui renvoie explicitement `False` (« rien à traiter ») n'est pas
  conservé dans l'audit ; tout autre retour (`None` compris, les cycles
  existants) l'est, comme avant ;
- les exécutions terminées plus vieilles que WORKER_RUN_RETENTION_DAYS
  (30 j par défaut) sont purgées, au plus une fois par heure.
"""

import asyncio
import signal
import time
import traceback
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.modules.worker.models import WorkerRun
from app.modules.worker.recovery import recover_interrupted_runs

settings = get_settings()

PURGE_EVERY_SECONDS = 3600

Cycle = Callable[[AsyncSession, asyncio.Event], Awaitable[bool | None]]


async def _start_run(factory: async_sessionmaker[AsyncSession]) -> int:
    async with factory() as db:
        run = WorkerRun(status="running")
        db.add(run)
        await db.commit()
        await db.refresh(run)
        return run.id


async def _finish_run(
    factory: async_sessionmaker[AsyncSession], run_id: int, status: str, error: str | None = None
) -> None:
    async with factory() as db:
        run = await db.get(WorkerRun, run_id)
        if run is None:
            return
        run.status = status
        run.error = error
        run.finished_at = datetime.now(timezone.utc)
        await db.commit()


async def _discard_run(factory: async_sessionmaker[AsyncSession], run_id: int) -> None:
    async with factory() as db:
        run = await db.get(WorkerRun, run_id)
        if run is not None:
            await db.delete(run)
            await db.commit()


async def run_once(
    factory: async_sessionmaker[AsyncSession], cycle: Cycle, shutdown: asyncio.Event
) -> str:
    """Un cycle audité. Renvoie "success", "idle" (non conservé) ou "failed".

    La ligne `running` est créée AVANT le cycle : un crash en plein travail
    reste visible (rattrapée en `interrupted` au boot suivant, recovery.py).
    """
    run_id = await _start_run(factory)
    try:
        async with factory() as db:
            # `shutdown` passé pour qu'un cycle bien élevé puisse s'arrêter
            # AU MILIEU d'un travail long, pas seulement entre deux cycles.
            did_work = await cycle(db, shutdown)
    except Exception as exc:  # noqa: BLE001 — un cycle cassé ne doit pas tuer la boucle
        await _finish_run(factory, run_id, "failed", error=f"{exc}\n{traceback.format_exc()}")
        return "failed"
    if did_work is False:
        await _discard_run(factory, run_id)
        return "idle"
    await _finish_run(factory, run_id, "success")
    return "success"


async def purge_old_runs(
    factory: async_sessionmaker[AsyncSession], retention_days: int, now: datetime | None = None
) -> int:
    """Supprime les exécutions TERMINÉES plus vieilles que `retention_days`."""
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=retention_days)
    async with factory() as db:
        result = await db.execute(
            delete(WorkerRun).where(WorkerRun.started_at < cutoff, WorkerRun.status != "running")
        )
        await db.commit()
        return result.rowcount or 0


async def main() -> None:
    from app.domain.worker_cycle import run_cycle

    shutdown = asyncio.Event()

    def _handle_signal(_signum, _frame) -> None:
        shutdown.set()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    recovered = await recover_interrupted_runs(SessionLocal)
    if recovered:
        print(f"worker: {recovered} exécution(s) interrompue(s) rattrapée(s) au boot")

    last_purge = float("-inf")
    while not shutdown.is_set():
        if time.monotonic() - last_purge >= PURGE_EVERY_SECONDS:
            try:
                purged = await purge_old_runs(SessionLocal, settings.worker_run_retention_days)
                if purged:
                    print(f"worker: {purged} exécution(s) de plus de "
                          f"{settings.worker_run_retention_days} j purgée(s)")
            except Exception:  # noqa: BLE001 — la purge ne doit jamais bloquer le travail
                traceback.print_exc()
            last_purge = time.monotonic()

        await run_once(SessionLocal, run_cycle, shutdown)

        try:
            await asyncio.wait_for(
                shutdown.wait(), timeout=settings.worker_interval_seconds
            )
        except asyncio.TimeoutError:
            pass


if __name__ == "__main__":
    asyncio.run(main())
