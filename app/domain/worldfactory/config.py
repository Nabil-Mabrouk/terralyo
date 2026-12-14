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
    lease_seconds: float = 60
    heartbeat_seconds: float = 30
    summary_seconds: float = 120
    # Supervisor loop runs on its own, independent of task execution.
    supervisor_interval_seconds: float = 1.0
    # A running task with a live lease but no progress for this long is "silent".
    silence_seconds: float = 90
    default_task_timeout_seconds: int = 300
    # How often an executing worker checks for cancel / extends its lease.
    control_poll_seconds: float = 1.0
    # task.progress events are coalesced to at most one per interval per task.
    progress_event_min_seconds: float = 2.0
    worker_concurrency: int = 2
    worker_capabilities: str = "cpu"

    # Budget / model gateway (docs/world-factory/contracts/budget.md).
    # Tenant cap in the run currency (whole tenant lifetime); 0 = no external
    # spending at all. The llm-proxy key's own budget stays the hard ceiling.
    tenant_budget_cap: str = "10"
    budget_alert_ratios: str = "0.5,0.8,0.95"
    provider_timeout_seconds: float = 30.0
    # Test-only switches: synthetic rate cards and the mock paid provider are
    # never usable in production (ENVIRONMENT=production refuses them).
    allow_synthetic_rates: bool = False
    mock_providers: bool = False
    # Admin diagnostic runs (real CPU work, silent phases) for ops checks.
    diagnostics: bool = False

    # M7 — agent runtime. Paid calls go through the fleet llm-proxy only
    # (LLM_PROXY_URL / LLM_PROXY_TOKEN, set by the operator, never in the repo).
    run_budget_max: str = "2"  # highest per-run cap a user may authorize
    agent_model: str = ""  # default model; must be listed by the proxy's /v1/models
    agent_max_output_tokens: int = 1200
    agent_max_repairs: int = 2  # bounded loop: invalid brief -> at most 2 repair calls
    disabled_skills: str = ""  # comma-separated handlers refused in any plan (D033)

    # M5 — remote workers (Blender / browser QA on a user's PC).
    # A ready task whose capability no live worker offers blocks its run after this delay.
    no_worker_grace_seconds: float = 60
    worker_token_days: int = 90
    remote_poll_seconds: float = 3.0
    # Visual QA loop: captures + deterministic rules + local fixes, bounded.
    qa_max_iterations: int = 3

    # M6 — geographic sources (IGN Géoplateforme, Licence Ouverte 2.0).
    # Off = no outbound geo call at all (geocoding and real-address worlds refused).
    geo_network: bool = True
    geo_timeout_seconds: float = 20.0
    geo_max_response_bytes: int = 15 * 1024 * 1024
    # Margin around the AOI radius, so that roads and navigation reach the edge.
    geo_aoi_margin_m: float = 10.0
    geo_max_radius_m: float = 200.0

    # Quotas (MVP).
    max_worlds_per_tenant: int = 50
    max_active_runs_per_tenant: int = 1


@lru_cache
def get_wf_settings() -> WFSettings:
    return WFSettings()
