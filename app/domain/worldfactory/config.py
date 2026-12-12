"""World Factory settings (env prefix WF_), separate from the chassis Settings."""

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class WFSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WF_", extra="ignore")

    # Minimum chassis role allowed to use World Factory. "admin" until the
    # security hardening milestone (M9) — the site is public on every push.
    min_role: str = "admin"

    # Blob storage: "db" (bytea, survives redeploys, visible from the worker)
    # or "fs" (requires the project data volume: project.data_volume).
    blob_storage: str = "db"
    blob_dir: Path = Path(os.environ.get("GITSKY_DATA_DIR", "./.local")) / "wf-blobs"
    max_blob_bytes: int = 20 * 1024 * 1024

    # Server-Sent Events.
    sse_keepalive_seconds: float = 15.0
    sse_poll_seconds: float = 0.5
    sse_auth_recheck_seconds: float = 30.0
    sse_batch: int = 200

    # Worker / supervisor.
    worker_poll_seconds: float = 1.0
    lease_seconds: int = 60
    heartbeat_seconds: int = 30
    summary_seconds: int = 120

    # Quotas (MVP).
    max_worlds_per_tenant: int = 50
    max_active_runs_per_tenant: int = 1


@lru_cache
def get_wf_settings() -> WFSettings:
    return WFSettings()
