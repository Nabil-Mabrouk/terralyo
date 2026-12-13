"""Canonical World Factory tables (prefix `wf_`, never colliding with chassis tables).

Portable SQLAlchemy (PostgreSQL in production, SQLite in local dev):
- ids are UUID strings (String(36)) generated server side;
- JSON uses JSONB on PostgreSQL;
- money is NUMERIC, never float.

Every private table carries `tenant_id` (docs/06-data-and-api.md).
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.core.database import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")


class Money(TypeDecorator):
    """Exact decimal money: NUMERIC(20,10) on PostgreSQL, decimal text on SQLite.

    SQLite has no exact decimal type (SQLAlchemy would go through float), so
    the local/dev dialect stores the canonical string. Python side is always
    `Decimal`; never float (docs/06-data-and-api.md).
    """

    impl = String(40)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Numeric(20, 10, asdecimal=True))
        return dialect.type_descriptor(String(40))

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        value = Decimal(value)
        return value if dialect.name == "postgresql" else format(value, "f")

    def process_result_value(self, value, dialect):
        return None if value is None else Decimal(value)


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _id_col() -> Column:
    return Column(String(36), primary_key=True, default=new_id)


def _created_col() -> Column:
    return Column(DateTime(timezone=True), nullable=False, default=utcnow)


class Tenant(Base):
    __tablename__ = "wf_tenants"

    id = _id_col()
    name = Column(String(200), nullable=False)
    # Personal tenant auto-created for a chassis user (one per user).
    personal_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=True
    )
    created_at = _created_col()


class Membership(Base):
    __tablename__ = "wf_memberships"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_wf_membership"),
        CheckConstraint("role IN ('owner','editor','viewer')", name="ck_wf_membership_role"),
    )

    id = _id_col()
    tenant_id = Column(String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(16), nullable=False)
    created_at = _created_col()


class World(Base):
    __tablename__ = "wf_worlds"

    id = _id_col()
    tenant_id = Column(
        String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = Column(String(200), nullable=False)
    input_mode = Column(String(16), nullable=False)  # prompt | address | transform | fixture
    prompt = Column(Text, nullable=True)
    brief = Column(JSONType, nullable=False, default=dict)
    seed = Column(Integer, nullable=False, default=0)
    schema_version = Column(Integer, nullable=False, default=1)
    # M6: area of interest of a real place (geo/aoi.py), None for fictional worlds.
    aoi = Column(JSONType, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = _created_col()
    soft_deleted_at = Column(DateTime(timezone=True), nullable=True)


class GeoAcquisition(Base):
    """Raw source data downloaded for an AOI (M6), immutable, cached per tenant.

    The bytes live in the CAS (`sha256`); the cache key covers source, dataset,
    request (layer, bbox, CRS, format, parameters) and the acquisition code
    version, so an identical request is never downloaded twice.
    """

    __tablename__ = "wf_geo_acquisitions"
    __table_args__ = (UniqueConstraint("tenant_id", "cache_key", name="uq_wf_geo_acquisition"),)

    id = _id_col()
    tenant_id = Column(
        String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    world_id = Column(String(36), ForeignKey("wf_worlds.id", ondelete="SET NULL"), nullable=True)
    source_id = Column(String(40), nullable=False)
    dataset = Column(String(120), nullable=False)
    request = Column(JSONType, nullable=False)
    cache_key = Column(String(64), nullable=False)
    sha256 = Column(String(64), ForeignKey("wf_blobs.sha256"), nullable=False)
    media_type = Column(String(100), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    feature_count = Column(Integer, nullable=False, default=0)
    # Latest update date of the reused information, when the source gives one.
    source_updated = Column(String(40), nullable=True)
    status = Column(String(16), nullable=False, default="complete")  # complete | partial
    acquired_at = _created_col()


class Branch(Base):
    __tablename__ = "wf_branches"
    __table_args__ = (UniqueConstraint("world_id", "name", name="uq_wf_branch_name"),)

    id = _id_col()
    tenant_id = Column(String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False)
    world_id = Column(
        String(36), ForeignKey("wf_worlds.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = Column(String(64), nullable=False, default="main")
    work_head = Column(String(36), nullable=True)
    stable_head = Column(String(36), nullable=True)
    # Last allocated durable event sequence (contiguous per branch).
    last_event_seq = Column(Integer, nullable=False, default=0)
    next_revision_ordinal = Column(Integer, nullable=False, default=0)
    active_mutation_run = Column(String(36), nullable=True)
    created_at = _created_col()


class Revision(Base):
    """Immutable revision. `manifest` is the materialized scene state.

    Materialized per revision for the MVP (100×100 m worlds, a few hundred
    entities); copy-on-write entity tables come with M2 if size requires it.
    """

    __tablename__ = "wf_revisions"
    __table_args__ = (
        UniqueConstraint("branch_id", "ordinal", name="uq_wf_revision_ordinal"),
        CheckConstraint(
            "status IN ('preview','validated','rejected')", name="ck_wf_revision_status"
        ),
    )

    id = _id_col()
    tenant_id = Column(String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False)
    branch_id = Column(
        String(36), ForeignKey("wf_branches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_id = Column(String(36), nullable=True)
    ordinal = Column(Integer, nullable=False)
    manifest = Column(JSONType, nullable=False)
    manifest_hash = Column(String(64), nullable=False)
    operations = Column(JSONType, nullable=False, default=list)
    patch_hash = Column(String(64), nullable=False)
    reason = Column(Text, nullable=False)
    status = Column(String(16), nullable=False, default="preview")
    playable = Column(Boolean, nullable=False, default=False)
    run_id = Column(String(36), nullable=True)
    task_id = Column(String(36), nullable=True)
    event_seq = Column(Integer, nullable=True)
    created_at = _created_col()


class Event(Base):
    """Durable, ordered journal per branch. SSE only distributes it."""

    __tablename__ = "wf_events"
    # The unique constraint's index also serves "events after seq N" reads.
    __table_args__ = (UniqueConstraint("branch_id", "seq", name="uq_wf_event_seq"),)

    id = _id_col()  # event_id on the wire
    tenant_id = Column(String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False)
    world_id = Column(String(36), nullable=False)
    branch_id = Column(
        String(36), ForeignKey("wf_branches.id", ondelete="CASCADE"), nullable=False
    )
    seq = Column(Integer, nullable=False)
    type = Column(String(48), nullable=False)
    schema_version = Column(Integer, nullable=False, default=1)
    run_id = Column(String(36), nullable=True)
    task_id = Column(String(36), nullable=True)
    payload = Column(JSONType, nullable=False)
    occurred_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class Blob(Base):
    """Content-addressed immutable bytes. Authorization only through BlobRef."""

    __tablename__ = "wf_blobs"

    sha256 = Column(String(64), primary_key=True)
    size_bytes = Column(Integer, nullable=False)
    media_type = Column(String(100), nullable=False)
    storage = Column(String(16), nullable=False)  # db | fs
    data = Column(LargeBinary, nullable=True)  # when storage == db
    created_at = _created_col()


class BlobRef(Base):
    """ACL: a tenant may read a blob only if one of its worlds references it."""

    __tablename__ = "wf_blob_refs"
    __table_args__ = (UniqueConstraint("tenant_id", "sha256", "world_id", name="uq_wf_blob_ref"),)

    id = _id_col()
    tenant_id = Column(
        String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sha256 = Column(String(64), ForeignKey("wf_blobs.sha256"), nullable=False)
    world_id = Column(String(36), ForeignKey("wf_worlds.id", ondelete="CASCADE"), nullable=False)
    created_at = _created_col()


RUN_STATUSES = (
    "queued", "planning", "running", "pausing", "paused", "cancelling",
    "cancelled", "succeeded", "partial", "blocked", "failed",
)
TASK_STATUSES = (
    "queued", "running", "validating", "succeeded", "failed", "blocked", "skipped", "cancelled",
)
# A blocked run is NOT terminal: it waits for a decision (reconcile + resume,
# or cancel) and keeps the branch mutation lock meanwhile.
TERMINAL_RUN = {"cancelled", "succeeded", "partial", "failed"}
TERMINAL_TASK = {"succeeded", "failed", "blocked", "skipped", "cancelled"}


class Run(Base):
    __tablename__ = "wf_runs"

    id = _id_col()
    tenant_id = Column(String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False)
    world_id = Column(String(36), ForeignKey("wf_worlds.id", ondelete="CASCADE"), nullable=False)
    branch_id = Column(String(36), ForeignKey("wf_branches.id", ondelete="CASCADE"), nullable=False)
    kind = Column(String(16), nullable=False)  # create | edit | fork
    status = Column(String(16), nullable=False, default="queued")
    plan = Column(JSONType, nullable=False, default=dict)
    budget_mode = Column(String(16), nullable=False, default="LOCAL_ONLY")
    budget_currency = Column(String(3), nullable=False, default="USD")
    budget_maximum = Column(String(32), nullable=False, default="0")
    error = Column(Text, nullable=True)
    created_at = _created_col()
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    last_heartbeat_at = Column(DateTime(timezone=True), nullable=True)
    last_summary_at = Column(DateTime(timezone=True), nullable=True)
    # Why the run waits for a decision (budget, unknown usage, provider timeout).
    blocked_reason = Column(Text, nullable=True)


class Task(Base):
    __tablename__ = "wf_tasks"
    __table_args__ = (
        UniqueConstraint("run_id", "position", name="uq_wf_task_position"),
        Index("ix_wf_tasks_claim", "status", "available_at"),
    )

    id = _id_col()
    tenant_id = Column(String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False)
    run_id = Column(String(36), ForeignKey("wf_runs.id", ondelete="CASCADE"), nullable=False)
    position = Column(Integer, nullable=False)
    # Stable step key inside the plan (DAG node name), e.g. "terrain".
    key = Column(String(64), nullable=True)
    handler = Column(String(64), nullable=False)
    title = Column(String(200), nullable=False)
    inputs = Column(JSONType, nullable=False, default=dict)
    depends_on = Column(JSONType, nullable=False, default=list)  # task ids
    weight = Column(Integer, nullable=False, default=1)
    # Worker capability required to claim it (cpu, later blender, gpu).
    capability = Column(String(32), nullable=False, default="cpu")
    timeout_seconds = Column(Integer, nullable=False, default=300)
    status = Column(String(16), nullable=False, default="queued")
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    # Lease + monotonic fencing token: only the current lease may submit.
    lease_owner = Column(String(64), nullable=True)
    lease_expires_at = Column(DateTime(timezone=True), nullable=True)
    fence = Column(Integer, nullable=False, default=0)
    available_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    result = Column(JSONType, nullable=True)
    error = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    # Durable resume point written by the handler (fenced); survives retries.
    checkpoint = Column(JSONType, nullable=True)
    progress = Column(JSONType, nullable=True)  # {"fraction": 0..1|null, "message": str}
    last_progress_at = Column(DateTime(timezone=True), nullable=True)


class Worker(Base):
    """Registered worker process (identity, capabilities, liveness)."""

    __tablename__ = "wf_workers"

    id = Column(String(64), primary_key=True)
    hostname = Column(String(200), nullable=False)
    pid = Column(Integer, nullable=False)
    capabilities = Column(JSONType, nullable=False, default=list)
    versions = Column(JSONType, nullable=False, default=dict)
    max_concurrency = Column(Integer, nullable=False, default=1)
    status = Column(String(16), nullable=False, default="active")  # active | stopped
    started_at = _created_col()
    last_seen_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    # M5: "local" = server-side process (every tenant), "remote" = an agent on a
    # user's machine, authenticated by a worker token and bound to ONE tenant.
    kind = Column(String(16), nullable=False, default="local")
    tenant_id = Column(String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"),
                       nullable=True, index=True)
    label = Column(String(80), nullable=True)


class WorkerToken(Base):
    """Credential of a remote worker agent (M5): scoped to one tenant and a set
    of capabilities, expiring, revocable. Only the SHA-256 of the secret is
    stored; the secret is shown once, at creation."""

    __tablename__ = "wf_worker_tokens"

    id = _id_col()
    tenant_id = Column(String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"),
                       nullable=False, index=True)
    label = Column(String(80), nullable=False)
    secret_sha256 = Column(String(64), nullable=False)
    capabilities = Column(JSONType, nullable=False, default=list)
    created_by = Column(Integer, nullable=False)
    created_at = _created_col()
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)


class ModelRate(Base):
    """Versioned rate card line (studio-wide). Prices are decimal strings per unit."""

    __tablename__ = "wf_model_rates"
    __table_args__ = (UniqueConstraint("rate_id", name="uq_wf_model_rate"),)

    id = _id_col()
    rate_id = Column(String(120), nullable=False)
    provider = Column(String(64), nullable=False)
    model = Column(String(120), nullable=False)
    currency = Column(String(3), nullable=False)
    unit_prices = Column(JSONType, nullable=False)  # bucket -> decimal string
    effective_from = Column(DateTime(timezone=True), nullable=False)
    effective_to = Column(DateTime(timezone=True), nullable=True)
    source_url = Column(Text, nullable=True)
    retrieved_at = Column(DateTime(timezone=True), nullable=True)
    # Synthetic rates exist for tests only and are refused unless allowed.
    synthetic = Column(Boolean, nullable=False, default=False)
    created_at = _created_col()


class BudgetScope(Base):
    """A spending cap (tenant, world, run or task). Rows are locked in id order."""

    __tablename__ = "wf_budget_scopes"
    __table_args__ = (
        UniqueConstraint("tenant_id", "kind", "ref", name="uq_wf_budget_scope"),
        CheckConstraint("kind IN ('tenant','world','run','task')", name="ck_wf_budget_scope_kind"),
    )

    id = _id_col()
    tenant_id = Column(String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False)
    kind = Column(String(16), nullable=False)
    ref = Column(String(36), nullable=False)
    currency = Column(String(3), nullable=False, default="USD")
    cap = Column(Money(), nullable=False)
    blocked_reason = Column(Text, nullable=True)  # set on overrun / unknown usage
    created_at = _created_col()


class ModelCall(Base):
    """Ledger line: one gateway call (reservation, usage, computed and billed cost)."""

    __tablename__ = "wf_model_calls"
    __table_args__ = (
        UniqueConstraint("tenant_id", "call_key", name="uq_wf_model_call_key"),
        UniqueConstraint("provider", "account", "provider_request_id",
                         name="uq_wf_model_call_provider_request"),
        CheckConstraint(
            "status IN ('reserved','settled','unknown','refused','released')",
            name="ck_wf_model_call_status"),
        Index("ix_wf_model_calls_run", "run_id"),
    )

    id = _id_col()
    tenant_id = Column(String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False)
    run_id = Column(String(36), nullable=True)
    task_id = Column(String(36), nullable=True)
    # Idempotency of a billable step: "<task_id>:<step>[#retry]".
    call_key = Column(String(200), nullable=False)
    retry_of = Column(String(36), nullable=True)
    purpose = Column(String(120), nullable=False)
    provider = Column(String(64), nullable=False)
    account = Column(String(64), nullable=False, default="default")
    model = Column(String(120), nullable=False)
    local = Column(Boolean, nullable=False, default=False)
    rate_id = Column(String(120), nullable=True)
    currency = Column(String(3), nullable=False, default="USD")
    status = Column(String(16), nullable=False)
    reserved = Column(Money(), nullable=False, default=Decimal("0"))
    computed = Column(Money(), nullable=True)  # estimated_from_usage
    billed = Column(Money(), nullable=True)  # from reconciliation only
    quantities = Column(JSONType, nullable=True)
    raw_usage = Column(JSONType, nullable=True)  # redacted provider usage
    provider_request_id = Column(String(200), nullable=True)
    response = Column(JSONType, nullable=True)  # replayed on retry, never re-billed
    reason = Column(Text, nullable=True)  # routing reason or refusal
    error = Column(Text, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    created_at = _created_col()
    settled_at = Column(DateTime(timezone=True), nullable=True)


class BudgetCharge(Base):
    """Which scopes a call is charged against (a call hits several caps)."""

    __tablename__ = "wf_budget_charges"
    __table_args__ = (UniqueConstraint("call_id", "scope_id", name="uq_wf_budget_charge"),
                      Index("ix_wf_budget_charges_scope", "scope_id"))

    id = _id_col()
    call_id = Column(String(36), ForeignKey("wf_model_calls.id", ondelete="CASCADE"),
                     nullable=False)
    scope_id = Column(String(36), ForeignKey("wf_budget_scopes.id", ondelete="CASCADE"),
                      nullable=False)


class IdempotencyKey(Base):
    __tablename__ = "wf_idempotency"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", "route", "key", name="uq_wf_idempotency"),
    )

    id = _id_col()
    tenant_id = Column(String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, nullable=False)
    route = Column(String(200), nullable=False)
    key = Column(String(200), nullable=False)
    request_hash = Column(String(64), nullable=False)
    response = Column(JSONType, nullable=False)
    status_code = Column(Integer, nullable=False)
    created_at = _created_col()


class Asset(Base):
    """Logical catalogue entry, owned by a tenant (reused across its worlds)."""

    __tablename__ = "wf_assets"
    __table_args__ = (UniqueConstraint("tenant_id", "asset_id", name="uq_wf_asset_logical"),)

    id = _id_col()
    tenant_id = Column(
        String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_id = Column(String(120), nullable=False)  # logical id, e.g. building-volume
    category = Column(String(120), nullable=False)
    tags = Column(JSONType, nullable=False, default=list)
    created_at = _created_col()


class AssetVersion(Base):
    """Immutable published version. Content never changes once written."""

    __tablename__ = "wf_asset_versions"
    __table_args__ = (
        UniqueConstraint("asset_pk", "version", name="uq_wf_asset_version"),
        CheckConstraint("status IN ('candidate','validated')", name="ck_wf_asset_version_status"),
    )

    id = _id_col()
    tenant_id = Column(String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False)
    asset_pk = Column(String(36), ForeignKey("wf_assets.id", ondelete="CASCADE"), nullable=False)
    version = Column(String(32), nullable=False)
    manifest = Column(JSONType, nullable=False)
    manifest_hash = Column(String(64), nullable=False)
    sha256 = Column(String(64), ForeignKey("wf_blobs.sha256"), nullable=False)
    media_type = Column(String(100), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    # Canonical hash of generator id/version + parameters: the build cache key.
    cache_key = Column(String(64), nullable=True)
    status = Column(String(16), nullable=False, default="validated")
    created_at = _created_col()


class PlaySave(Base):
    """One play save per user and branch (M4). `state` is validated and capped by
    play.py; it references entities by stable id and records the stable
    revision it was taken on, so it can be migrated to a newer stable head."""

    __tablename__ = "wf_play_saves"
    __table_args__ = (
        UniqueConstraint("tenant_id", "branch_id", "user_id", name="uq_wf_play_save"),
    )

    id = _id_col()
    tenant_id = Column(String(36), ForeignKey("wf_tenants.id", ondelete="CASCADE"), nullable=False)
    branch_id = Column(String(36), ForeignKey("wf_branches.id", ondelete="CASCADE"),
                       nullable=False, index=True)
    user_id = Column(Integer, nullable=False)
    revision_id = Column(String(36), nullable=False)
    schema_version = Column(Integer, nullable=False, default=1)
    state = Column(JSONType, nullable=False)
    created_at = _created_col()
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
