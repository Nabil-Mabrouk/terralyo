"""Prepare a local E2E database: all migration chains + one admin account.

Usage: DATABASE_URL=... E2E_ADMIN_PASSWORD=... python e2e/scripts/prepare_db.py
Local development only; never run against production.
"""

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sqlalchemy import select  # noqa: E402

from app.core.auth.security import hash_password  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.core.models import User, UserRole  # noqa: E402
from scripts.migrate import run_migrations  # noqa: E402


async def ensure_admin(email: str, password: str) -> None:
    async with SessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if user is None:
            db.add(User(email=email, hashed_password=hash_password(password), role=UserRole.admin))
            await db.commit()


if __name__ == "__main__":
    url = os.environ["DATABASE_URL"]
    if "localhost" not in url and "127.0.0.1" not in url:
        raise SystemExit("refusing to prepare a non-local database")
    print("migrations:", run_migrations(url, get_settings()))
    asyncio.run(ensure_admin(os.environ.get("E2E_ADMIN_EMAIL", "admin@terralyo-e2e.dev"),
                             os.environ["E2E_ADMIN_PASSWORD"]))
    print("admin ready")
