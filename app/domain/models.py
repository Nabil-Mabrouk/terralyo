"""Modèles métier de terralyo.

Les tables World Factory vivent dans app/domain/worldfactory/models.py ; les
importer ici les enregistre sur Base.metadata (create_all en dev, autogenerate
Alembic de la chaîne `domain`).
"""

import app.core.models  # noqa: F401  (users: target of wf_* foreign keys)
from app.domain.worldfactory import models as worldfactory_models  # noqa: F401
