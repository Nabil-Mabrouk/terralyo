"""Cycle métier du worker — World Factory supervisor + task executor.

Le châssis (app/modules/worker/runner.py) appelle run_cycle à intervalle
WORKER_INTERVAL_SECONDS (1 h par défaut). World Factory a besoin d'une file
réactive : ce cycle ne rend donc la main qu'à l'arrêt (SIGTERM, à chaque
déploiement). Il reste résumable : chaque tâche est protégée par un bail
(lease) et un jeton de fencing, un bail expiré est repris par le superviseur
au démarrage suivant, et une tâche ne publie qu'atomiquement.
"""

import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal
from app.domain.worldfactory.handlers import HANDLERS
from app.domain.worldfactory.runs import serve


async def run_cycle(db: AsyncSession, stop_requested: asyncio.Event) -> bool | None:
    # The chassis session is not used: each step opens short transactions so
    # no connection or lock is held while a task executes.
    await db.close()
    await serve(SessionLocal, HANDLERS, stop_requested)
    return None
