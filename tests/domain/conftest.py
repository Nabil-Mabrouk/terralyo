"""Test harness for app/domain (World Factory).

SQLite by default; set WF_TEST_DATABASE_URL to run the same suite on
PostgreSQL (row locks, SKIP LOCKED), e.g.
  WF_TEST_DATABASE_URL=postgresql+asyncpg://wf:wf@localhost:55432/wf_test
The database is recreated by the `fresh_db` fixture (used by `client`). No network call, no model call.
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

_url = os.environ.get("WF_TEST_DATABASE_URL")
if not _url:
    _url = f"sqlite+aiosqlite:///{Path(tempfile.mkdtemp()) / 'wf-test.db'}"
os.environ["DATABASE_URL"] = _url
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("WF_SSE_POLL_SECONDS", "0.05")
os.environ.setdefault("WF_WORKER_POLL_SECONDS", "0.05")

import httpx  # noqa: E402
import pytest  # noqa: E402

import app.core.models  # noqa: E402,F401
import app.domain.models  # noqa: E402,F401
from app.core.auth.security import create_access_token  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.main import app  # noqa: E402
from app.core.models import User, UserRole  # noqa: E402
from app.domain.worldfactory.handlers import HANDLERS  # noqa: E402
from app.domain.worldfactory.runs import execute_one, supervise  # noqa: E402

IS_POSTGRES = _url.startswith("postgresql")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def fresh_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


async def make_user(email: str, role: UserRole = UserRole.admin) -> tuple[User, dict]:
    async with SessionLocal() as db:
        user = User(email=email, hashed_password="x", role=role)
        db.add(user)
        await db.commit()
        await db.refresh(user)
    token = create_access_token(user.id, role=role.value)
    return user, {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def client(fresh_db):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def drain_worker(max_steps: int = 50) -> int:
    """Run supervisor + executor until idle; returns tasks processed."""
    processed = 0
    for _ in range(max_steps):
        await supervise(SessionLocal)
        if not await execute_one(SessionLocal, HANDLERS):
            await supervise(SessionLocal)
            return processed
        processed += 1
    raise AssertionError("worker did not become idle")


PROMPT_BODY = {
    "mode": "prompt",
    "prompt": "village de pêcheurs méditerranéen au coucher du soleil",
    "budget": {"mode": "LOCAL_ONLY", "currency": "USD", "maximum": "0"},
    "seed": 42,
}
