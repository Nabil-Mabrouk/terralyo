"""Budget ledger: scopes, reservations, settlement, unknown usage, reconciliation.

Rules (docs/world-factory/contracts/budget.md, docs/08-security-and-cost.md):
- money is `Decimal` end to end (NUMERIC in PostgreSQL), rounded only for display;
- available = cap - recognised cost - open reservations (reserved + unknown);
- a reservation locks every scope row it charges, in id order, so two
  concurrent calls can never spend the same balance twice;
- an interrupted or timed-out call keeps its reservation (status `unknown`)
  until a human reconciles it with the provider: never released without proof;
- an overrun (provider charged more than the bound) is recorded in full and
  blocks the scopes for new calls.
"""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.errors import WFError, conflict, not_found
from app.domain.worldfactory.models import BudgetCharge, BudgetScope, ModelCall, Run, utcnow

ZERO = Decimal("0")
OPEN = ("reserved", "unknown")


def money(value: object) -> Decimal:
    """Parse an amount exactly (never via float)."""
    if isinstance(value, float):
        raise TypeError("money must not be a float")
    try:
        amount = Decimal(str(value))
    except Exception as exc:  # noqa: BLE001
        raise WFError(422, "invalid_amount", f"invalid amount: {value!r}") from exc
    if not amount.is_finite() or amount < 0:
        raise WFError(422, "invalid_amount", f"invalid amount: {value!r}")
    return amount


def fmt(amount: Decimal | None) -> str | None:
    """Canonical wire string, exact, without exponent or trailing zeros."""
    if amount is None:
        return None
    text = format(amount.normalize(), "f")
    return text if text != "-0" else "0"


def recognised(call: ModelCall) -> Decimal:
    """Cost counted against a cap: billed if reconciled, else computed, else the reservation."""
    if call.status in OPEN:
        return call.reserved or ZERO
    if call.status == "settled":
        if call.billed is not None:
            return call.billed
        return call.computed if call.computed is not None else (call.reserved or ZERO)
    return ZERO


@dataclass
class ScopeUsage:
    scope: BudgetScope
    computed: Decimal
    reserved: Decimal
    unknown: Decimal
    billed: Decimal

    @property
    def used(self) -> Decimal:
        return self.computed + self.reserved + self.unknown

    @property
    def available(self) -> Decimal:
        return self.scope.cap - self.used

    def wire(self) -> dict:
        return {"kind": self.scope.kind, "ref": self.scope.ref, "currency": self.scope.currency,
                "cap": fmt(self.scope.cap), "computed": fmt(self.computed),
                "reserved": fmt(self.reserved), "unknown": fmt(self.unknown),
                "billed": fmt(self.billed), "available": fmt(self.available),
                "blocked_reason": self.scope.blocked_reason}


async def ensure_scope(db: AsyncSession, tenant_id: str, kind: str, ref: str, cap: Decimal,
                       currency: str) -> BudgetScope:
    """Get or create a scope. The cap of an existing scope is never changed here."""
    query = select(BudgetScope).where(BudgetScope.tenant_id == tenant_id,
                                      BudgetScope.kind == kind, BudgetScope.ref == ref)
    scope = (await db.execute(query)).scalar_one_or_none()
    if scope is not None:
        return scope
    try:
        async with db.begin_nested():
            scope = BudgetScope(tenant_id=tenant_id, kind=kind, ref=ref, cap=cap,
                                currency=currency)
            db.add(scope)
    except IntegrityError:  # created concurrently
        scope = (await db.execute(query)).scalar_one()
    return scope


async def run_scopes(db: AsyncSession, run: Run) -> list[BudgetScope]:
    settings = get_wf_settings()
    currency = run.budget_currency
    tenant = await ensure_scope(db, run.tenant_id, "tenant", run.tenant_id,
                                money(settings.tenant_budget_cap), currency)
    own = await ensure_scope(db, run.tenant_id, "run", run.id, money(run.budget_maximum),
                             currency)
    return [tenant, own]


async def lock_scopes(db: AsyncSession, scope_ids: list[str]) -> list[BudgetScope]:
    """Lock scope rows in a stable order (no deadlock between concurrent calls)."""
    return list((
        await db.execute(select(BudgetScope).where(BudgetScope.id.in_(scope_ids))
                         .order_by(BudgetScope.id).with_for_update()
                         .execution_options(populate_existing=True))
    ).scalars().all())


async def usage(db: AsyncSession, scope: BudgetScope) -> ScopeUsage:
    calls = (
        await db.execute(select(ModelCall).join(BudgetCharge, BudgetCharge.call_id == ModelCall.id)
                         .where(BudgetCharge.scope_id == scope.id))
    ).scalars().all()
    computed = reserved = unknown = billed = ZERO
    for call in calls:
        if call.status == "reserved":
            reserved += call.reserved or ZERO
        elif call.status == "unknown":
            unknown += call.reserved or ZERO
        elif call.status == "settled":
            computed += recognised(call)
            billed += call.billed or ZERO
    return ScopeUsage(scope, computed, reserved, unknown, billed)


def alert_ratios() -> list[Decimal]:
    return sorted(money(r.strip()) for r in get_wf_settings().budget_alert_ratios.split(",")
                  if r.strip())


@dataclass
class Reservation:
    ok: bool
    reason: str | None
    usages: list[ScopeUsage]
    warnings: list[dict]


async def reserve(db: AsyncSession, call: ModelCall, scopes: list[BudgetScope]) -> Reservation:
    """Check every cap and record the reservation atomically (caller commits).

    The call row must not be flushed yet; on refusal it is stored as `refused`.
    """
    locked = await lock_scopes(db, [s.id for s in scopes])
    usages = [await usage(db, scope) for scope in locked]
    bound = call.reserved
    reason = None
    for item in usages:
        if item.scope.currency != call.currency:
            reason = f"currency_mismatch:{item.scope.kind}"
        elif item.scope.blocked_reason:
            reason = f"scope_blocked:{item.scope.kind}:{item.scope.blocked_reason}"
        elif bound > item.available:
            reason = f"insufficient_budget:{item.scope.kind}"
        if reason:
            break
    warnings: list[dict] = []
    if reason:
        call.status = "refused"
        call.reason = reason
        call.reserved = ZERO
    else:
        call.status = "reserved"
        for item in usages:
            if item.scope.cap <= 0:
                continue
            before = item.used / item.scope.cap
            after = (item.used + bound) / item.scope.cap
            crossed = [r for r in alert_ratios() if before < r <= after]
            if crossed:
                warnings.append({"scope": item.scope.kind, "ratio": fmt(max(crossed)),
                                 "cap": fmt(item.scope.cap), "used": fmt(item.used + bound)})
    db.add(call)
    await db.flush()
    if not reason:
        for scope in locked:
            db.add(BudgetCharge(call_id=call.id, scope_id=scope.id))
        await db.flush()
        usages = [await usage(db, scope) for scope in locked]
    return Reservation(ok=reason is None, reason=reason, usages=usages, warnings=warnings)


async def charged_scopes(db: AsyncSession, call: ModelCall) -> list[BudgetScope]:
    ids = (await db.execute(select(BudgetCharge.scope_id)
                            .where(BudgetCharge.call_id == call.id))).scalars().all()
    return await lock_scopes(db, list(ids)) if ids else []


async def reconcile(db: AsyncSession, tenant_id: str, call_id: str, *, billed: object,
                    provider_request_id: str | None, note: str | None) -> ModelCall:
    """Close an unknown (or reserved, interrupted) call with the provider's figure."""
    call = (
        await db.execute(select(ModelCall).where(ModelCall.id == call_id,
                                                 ModelCall.tenant_id == tenant_id)
                         .with_for_update())
    ).scalar_one_or_none()
    if call is None:
        raise not_found("model call")
    if call.local:
        raise conflict("not_reconcilable", "local calls have no provider bill")
    amount = money(billed)
    if call.status == "settled" and call.billed is not None:
        if call.billed == amount:
            return call  # idempotent
        raise conflict("already_reconciled", "call already reconciled with another amount",
                       {"billed": fmt(call.billed)})
    if call.status not in ("unknown", "reserved", "settled"):
        raise conflict("not_reconcilable", f"call is {call.status}")
    scopes = await charged_scopes(db, call)
    call.billed = amount
    if call.computed is None:
        call.computed = amount
    if provider_request_id and not call.provider_request_id:
        call.provider_request_id = provider_request_id
    call.status = "settled"
    call.settled_at = utcnow()
    call.reason = f"{call.reason or ''} | reconciled: {note or 'provider bill'}".strip(" |")
    if amount > (call.reserved or ZERO):
        for scope in scopes:
            scope.blocked_reason = scope.blocked_reason or "overrun"
    return call


def call_wire(call: ModelCall, task_titles: dict[str, str] | None = None) -> dict:
    return {
        "call_id": call.id, "task_id": call.task_id,
        "task_title": (task_titles or {}).get(call.task_id or ""),
        "purpose": call.purpose, "provider": call.provider, "model": call.model,
        "local": call.local, "status": call.status, "currency": call.currency,
        "rate_id": call.rate_id, "reserved": fmt(call.reserved), "computed": fmt(call.computed),
        "billed": fmt(call.billed), "quantities": call.quantities,
        "provider_request_id": call.provider_request_id, "reason": call.reason,
        "error": call.error, "duration_ms": call.duration_ms, "retry_of": call.retry_of,
        "created_at": call.created_at.isoformat() if call.created_at else None,
    }


async def run_costs(db: AsyncSession, run: Run, task_titles: dict[str, str]) -> dict:
    """GET /runs/{id}/costs: computed / reserved / billed / unknown, per task and model."""
    calls = (
        await db.execute(select(ModelCall).where(ModelCall.run_id == run.id)
                         .order_by(ModelCall.created_at))
    ).scalars().all()
    external = [c for c in calls if not c.local]
    computed = sum((c.computed or ZERO for c in external if c.status == "settled"), ZERO)
    billed = sum((c.billed or ZERO for c in external if c.billed is not None), ZERO)
    reserved = sum((c.reserved or ZERO for c in external if c.status == "reserved"), ZERO)
    unknown = [c for c in external if c.status == "unknown"]
    by_task: dict[str, dict] = {}
    by_model: dict[str, dict] = {}
    for call in calls:
        for bucket, key in ((by_task, call.task_id or "-"),
                            (by_model, f"{call.provider}/{call.model}")):
            entry = bucket.setdefault(key, {"calls": 0, "computed": ZERO, "local_calls": 0})
            entry["calls"] += 1
            entry["local_calls"] += int(call.local)
            if call.status == "settled" and not call.local:
                entry["computed"] += call.computed or ZERO
    scopes = []
    scope_rows = (await db.execute(select(BudgetScope).where(
        BudgetScope.tenant_id == run.tenant_id,
        ((BudgetScope.kind == "run") & (BudgetScope.ref == run.id))
        | ((BudgetScope.kind == "tenant") & (BudgetScope.ref == run.tenant_id))))).scalars().all()
    for scope in scope_rows:
        scopes.append((await usage(db, scope)).wire())
    return {
        "run_id": run.id, "mode": run.budget_mode, "currency": run.budget_currency,
        "maximum": fmt(money(run.budget_maximum)),
        "computed": fmt(computed), "reserved": fmt(reserved), "billed": fmt(billed),
        "unknown": {"count": len(unknown),
                    "reserved": fmt(sum((c.reserved or ZERO for c in unknown), ZERO))},
        "estimated_from_usage": True,
        "local_calls": sum(1 for c in calls if c.local),
        "external_calls": len(external),
        "refused_calls": sum(1 for c in calls if c.status == "refused"),
        "scopes": scopes,
        "by_task": [{"task_id": k, "task_title": task_titles.get(k), "calls": v["calls"],
                     "local_calls": v["local_calls"], "computed": fmt(v["computed"])}
                    for k, v in by_task.items()],
        "by_model": [{"model": k, "calls": v["calls"], "local_calls": v["local_calls"],
                      "computed": fmt(v["computed"])} for k, v in by_model.items()],
        "lines": [call_wire(c, task_titles) for c in calls],
    }


async def run_cost_brief(db: AsyncSession, run: Run) -> dict:
    """Small figure set for events and summaries."""
    calls = (await db.execute(select(ModelCall).where(ModelCall.run_id == run.id))).scalars().all()
    external = [c for c in calls if not c.local]
    return {
        "currency": run.budget_currency,
        "maximum": fmt(money(run.budget_maximum)),
        "computed": fmt(sum((c.computed or ZERO for c in external if c.status == "settled"),
                            ZERO)),
        "reserved": fmt(sum((c.reserved or ZERO for c in external if c.status == "reserved"),
                            ZERO)),
        "unknown": sum(1 for c in external if c.status == "unknown"),
        "local_calls": sum(1 for c in calls if c.local),
        "refused_calls": sum(1 for c in calls if c.status == "refused"),
    }
