"""Routeurs métier de terralyo.

Le core monte tout attribut de ce module dont le nom finit par `_router`.
"""

from app.domain.worldfactory.api import router as worldfactory_router  # noqa: F401
