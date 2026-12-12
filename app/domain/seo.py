"""Pages publiques du projet pour le sitemap — VOTRE code (app/domain/).

Fichier « à vous » (AGENTS.md) : créé une fois par le châssis, jamais réécrit
par `copier update`. Le sitemap du châssis (`app/core/seo.py`, Chap 10) liste
déjà la page d'accueil et les pages publiques des modules actifs (tutoriels,
produits) ; ajoutez ici les pages publiques de VOTRE métier, pour que les
moteurs de recherche les découvrent.

`public_paths(db)` renvoie une liste de chemins relatifs (`"/radio"`) ou de
couples `(chemin, lastmod)` — `lastmod` au format AAAA-MM-JJ. N'y mettez
jamais une page privée (compte, administration) : elle doit rester hors index.

Exemple :

    from sqlalchemy import select
    from app.domain.models import Artist

    async def public_paths(db):
        artists = (await db.execute(select(Artist))).scalars().all()
        return ["/radio", "/chart"] + [
            (f"/artists/{a.id}", a.updated_at.date().isoformat()) for a in artists
        ]
"""

from sqlalchemy.ext.asyncio import AsyncSession


async def public_paths(db: AsyncSession) -> list[str | tuple[str, str]]:
    return []
