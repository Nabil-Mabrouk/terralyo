"""Model gateway: the only path from a task to a model, local or external.

Fail closed (docs/world-factory/contracts/budget.md):
- LOCAL_ONLY runs never reach a non-local provider (the provider is not called);
- an external call needs an effective rate card and a computable upper bound,
  reserved atomically on every scope BEFORE the call, outside any transaction
  during the call;
- timeout / missing usage / unmapped bucket => `unknown`, reservation kept,
  task blocked until reconciliation; never a blind retry;
- a retried task replays a settled call's stored response instead of paying
  again (idempotency key = task id + step).

Providers: a deterministic local interpreter (always), the fleet llm-proxy
when the operator configured it (M7, planner/proxy.py: no key in the project)
and, in tests only, a synthetic paid provider scripted by the request. Only a
skill whose manifest allows paid models may reach a non-local provider.
"""

import asyncio
import os
import time
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.worldfactory import journal, ledger
from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.errors import WFError
from app.domain.worldfactory.models import ModelCall, ModelRate, Run, new_id, utcnow
from app.domain.worldfactory.runs import TaskBlocked, TaskContext


@dataclass
class ModelRequest:
    purpose: str
    provider: str
    model: str
    payload: dict
    # Upper bound per billing bucket (tokens, images, seconds...). Required for
    # an external call: without it the cost cannot be bounded => refused.
    max_units: dict[str, int] = field(default_factory=dict)
    reason: str = ""


@dataclass
class ProviderReply:
    output: dict
    usage: dict | None
    request_id: str | None


class ProviderUnbilledError(Exception):
    """The provider proves the call was rejected before any billable work."""


class Provider(Protocol):
    name: str
    local: bool
    account: str

    async def invoke(self, request: ModelRequest) -> ProviderReply: ...

    def normalize(self, usage: dict) -> dict[str, int] | None: ...


# ------------------------------------------------------------------ providers

class LocalRulesProvider:
    """Deterministic local interpreter (no network, no API cost)."""

    name = "local-rules"
    local = True
    account = "local"
    models = {"intent-fr@1", "brief-fr@1"}

    def __init__(self) -> None:
        self.calls = 0

    async def invoke(self, request: ModelRequest) -> ProviderReply:
        from app.domain.worldfactory.edits import parse_intent  # local import: no cycle

        self.calls += 1
        if request.model not in self.models:
            raise ProviderUnbilledError(f"unknown local model {request.model}")
        payload = request.payload
        if request.model == "brief-fr@1":
            from app.domain.worldfactory.planner.brief import interpret_local

            return ProviderReply(output={"brief": interpret_local(str(payload.get("prompt", "")))},
                                 usage={"local": True}, request_id=None)
        try:
            intent = parse_intent(str(payload.get("prompt", "")), payload.get("entity") or {})
            output = {"intent": intent}
        except WFError as exc:
            output = {"refused": {"code": exc.code, "message": exc.message}}
        return ProviderReply(output=output, usage={"local": True}, request_id=None)

    def normalize(self, usage: dict) -> dict[str, int] | None:
        return {}


class SyntheticPaidProvider:
    """TEST ONLY. Synthetic prices, scripted behaviour via payload["mock"]:
    ok | slow | timeout | no_usage | overrun | unmapped | error_unbilled | error_unknown.
    Usage is shaped like a messages API (input/cache read/output tokens)."""

    name = "mock-paid"
    local = False
    account = "test-account"

    def __init__(self) -> None:
        self.calls = 0

    async def invoke(self, request: ModelRequest) -> ProviderReply:
        self.calls += 1
        mode = request.payload.get("mock", "ok")
        request_id = f"mock-{new_id()}"
        if mode == "timeout":
            await asyncio.sleep(3600)
        if mode == "slow":
            await asyncio.sleep(float(request.payload.get("delay", 0.5)))
        if mode == "error_unbilled":
            raise ProviderUnbilledError("synthetic 400: rejected before processing")
        if mode == "error_unknown":
            raise RuntimeError("synthetic connection reset after send")
        max_out = request.max_units.get("output", 0)
        usage = {"input_tokens": int(request.payload.get("input_tokens", 1000)),
                 "cache_read_input_tokens": int(request.payload.get("cached_tokens", 0)),
                 "output_tokens": min(int(request.payload.get("output_tokens", 500)), max_out)}
        if mode == "overrun":
            usage["output_tokens"] = max_out * 3
        if mode == "unmapped":
            usage["server_tool_use"] = {"web_search_requests": 1}
        return ProviderReply(output={"text": f"synthetic answer to {request.purpose}"},
                             usage=None if mode == "no_usage" else usage,
                             request_id=request_id)

    def normalize(self, usage: dict) -> dict[str, int] | None:
        known = {"input_tokens", "cache_read_input_tokens", "output_tokens"}
        if set(usage) - known:
            return None  # unmapped billable category => cost unknown, never 0
        cached = int(usage.get("cache_read_input_tokens", 0))
        return {"input_uncached": int(usage.get("input_tokens", 0)),
                "input_cached": cached,
                "output": int(usage.get("output_tokens", 0))}


_REGISTRY: dict[str, Provider] = {}


def registry() -> dict[str, Provider]:
    if not _REGISTRY:
        _REGISTRY["local-rules"] = LocalRulesProvider()
        from app.domain.worldfactory.planner import proxy  # late: proxy imports this module

        if proxy.configured():
            _REGISTRY[proxy.PROVIDER] = proxy.LLMProxyProvider()
        if get_wf_settings().mock_providers and not _production():
            _REGISTRY["mock-paid"] = SyntheticPaidProvider()
    return _REGISTRY


def reset_registry() -> None:
    _REGISTRY.clear()


def _production() -> bool:
    return os.environ.get("ENVIRONMENT", "").lower() == "production"


# --------------------------------------------------------------------- rates

async def effective_rate(db: AsyncSession, provider: str, model: str) -> ModelRate | None:
    now = utcnow()
    return (
        await db.execute(
            select(ModelRate).where(ModelRate.provider == provider, ModelRate.model == model,
                                    ModelRate.effective_from <= now,
                                    or_(ModelRate.effective_to.is_(None),
                                        ModelRate.effective_to > now))
            .order_by(ModelRate.effective_from.desc()).limit(1))
    ).scalar_one_or_none()


def price(rate: ModelRate, quantities: dict[str, int]) -> Decimal | None:
    """Sum of quantity x unit price over disjoint buckets; None if a bucket has no price."""
    total = ledger.ZERO
    for bucket, quantity in quantities.items():
        if quantity == 0:
            continue
        unit = rate.unit_prices.get(bucket)
        if unit is None:
            return None
        total += Decimal(int(quantity)) * ledger.money(unit)
    return total


# ---------------------------------------------------------------------- call

def _blocked(code: str, message: str, details: dict | None = None) -> TaskBlocked:
    return TaskBlocked(code, message, details or {})


async def _emit(db: AsyncSession, ctx: TaskContext, type_: str, payload: dict) -> None:
    branch = await journal.lock_branch(db, ctx.branch_id, ctx.tenant_id)
    await journal.append_event(db, branch, type_, payload, run_id=ctx.run_id, task_id=ctx.task_id)


async def _previous(db: AsyncSession, ctx: TaskContext, key: str) -> list[ModelCall]:
    return list((
        await db.execute(select(ModelCall).where(
            ModelCall.tenant_id == ctx.tenant_id,
            or_(ModelCall.call_key == key, ModelCall.call_key.like(f"{key}#%")))
            .order_by(ModelCall.created_at.desc()).with_for_update())
    ).scalars().all())


async def call(factory: async_sessionmaker[AsyncSession], ctx: TaskContext, step: str,
               request: ModelRequest) -> dict:
    """Run one model call for a task step through budget, then the provider."""
    settings = get_wf_settings()
    key = f"{ctx.task_id}:{step}"
    provider = registry().get(request.provider)

    async with factory() as db:
        # Lock order: branch first (events), then call rows, then scopes.
        branch = await journal.lock_branch(db, ctx.branch_id, ctx.tenant_id)
        previous = await _previous(db, ctx, key)
        retry_of = None
        if previous:
            last = previous[0]
            if last.status == "settled" and last.response is not None:
                replay = dict(last.response)
                await db.rollback()
                return replay  # replay: the provider is NOT called again
            if last.status in ("reserved", "unknown"):
                if last.status == "reserved":
                    # The worker died during the call: the provider may have
                    # billed it. Keep the reservation, demand reconciliation.
                    last.status = "unknown"
                    last.error = "interrupted: worker lost during the call"
                await journal.append_event(
                    db, branch, "budget.blocked",
                    {"reason": "unknown_usage", "call_id": last.id,
                     "message": "Usage d'un appel précédent inconnu : rapprochement requis"},
                    run_id=ctx.run_id, task_id=ctx.task_id)
                await db.commit()
                raise _blocked("unknown_usage", "previous call has unknown usage; reconcile it",
                               {"call_id": last.id})
            retry_of = last.id
            key = f"{ctx.task_id}:{step}#{len(previous)}"

        run = await db.get(Run, ctx.run_id)
        line = ModelCall(id=new_id(), tenant_id=ctx.tenant_id, run_id=ctx.run_id,
                         task_id=ctx.task_id, call_key=key, retry_of=retry_of,
                         purpose=request.purpose, provider=request.provider,
                         account=getattr(provider, "account", "unknown"), model=request.model,
                         local=bool(provider and provider.local), currency=run.budget_currency,
                         status="reserved", reserved=ledger.ZERO, reason=request.reason or None)

        refusal: tuple[str, str] | None = None
        reservation = None
        if provider is None:
            refusal = ("provider_unavailable", f"provider {request.provider} is not configured")
        elif not provider.local:
            from app.domain.worldfactory.planner import skills  # late: skills -> handlers

            if not skills.paid_model_allowed(ctx.handler):
                refusal = ("skill_not_paid", f"skill {ctx.handler} may not call a paid model")
            elif run.budget_mode == "LOCAL_ONLY":
                refusal = ("local_only", "LOCAL_ONLY run: external providers are not called")
            else:
                rate = await effective_rate(db, request.provider, request.model)
                if rate is None:
                    refusal = ("rate_missing", "no effective rate card for this model")
                elif rate.synthetic and (_production() or not settings.allow_synthetic_rates):
                    refusal = ("rate_synthetic", "synthetic rates are refused here")
                elif rate.currency != run.budget_currency:
                    refusal = ("currency_mismatch", "rate currency differs from the run budget")
                else:
                    bound = price(rate, request.max_units) if request.max_units else None
                    if bound is None:
                        refusal = ("bound_unknown", "upper bound cannot be computed")
                    else:
                        line.rate_id = rate.rate_id
                        line.reserved = bound
                        scopes = await ledger.run_scopes(db, run)
                        reservation = await ledger.reserve(db, line, scopes)
                        if not reservation.ok:
                            refusal = ("budget_exceeded", reservation.reason or "refused")

        if refusal:
            line.status = "refused"
            line.reserved = ledger.ZERO
            line.reason = f"{refusal[0]}: {refusal[1]}"
            db.add(line)
            await journal.append_event(
                db, branch, "budget.blocked",
                {"reason": refusal[0], "message": refusal[1], "call_id": line.id,
                 "provider": request.provider, "model": request.model,
                 "provider_called": False},
                run_id=ctx.run_id, task_id=ctx.task_id)
            await db.commit()
            raise _blocked(refusal[0], refusal[1], {"call_id": line.id})

        if line.local:
            db.add(line)
        else:
            for warning in reservation.warnings:
                await journal.append_event(db, branch, "budget.warning", warning,
                                           run_id=ctx.run_id, task_id=ctx.task_id)
            await journal.append_event(
                db, branch, "budget.updated",
                {"call_id": line.id, "status": "reserved", "reserved": ledger.fmt(line.reserved),
                 "scopes": [u.wire() for u in reservation.usages]},
                run_id=ctx.run_id, task_id=ctx.task_id)
        call_id = line.id
        await db.commit()

    # ---- provider call, outside any transaction
    started = time.perf_counter()
    reply: ProviderReply | None = None
    failure: tuple[str, str] | None = None
    try:
        reply = await asyncio.wait_for(provider.invoke(request),
                                       timeout=settings.provider_timeout_seconds)
    except asyncio.TimeoutError:
        failure = ("unknown", f"provider timeout after {settings.provider_timeout_seconds}s")
    except ProviderUnbilledError as exc:
        failure = ("released", str(exc))
    except asyncio.CancelledError:
        # Cancelled mid-call (run cancel / task timeout): billing is uncertain.
        await _settle_failure(factory, ctx, call_id, "unknown", "cancelled during the call",
                              started)
        raise
    except Exception as exc:  # noqa: BLE001 — unknown whether billed
        failure = ("unknown", f"{type(exc).__name__}: {exc}")
    if failure:
        await _settle_failure(factory, ctx, call_id, failure[0], failure[1], started)
        if failure[0] == "released":
            raise WFError(502, "provider_rejected", failure[1])
        code = "provider_timeout" if "timeout" in failure[1] else "unknown_usage"
        raise _blocked(code, failure[1], {"call_id": call_id})

    return await _settle_success(factory, ctx, call_id, provider, reply, started)


async def _settle_failure(factory, ctx: TaskContext, call_id: str, status: str, error: str,
                          started: float) -> None:
    async with factory() as db:
        branch = await journal.lock_branch(db, ctx.branch_id, ctx.tenant_id)
        line = await db.get(ModelCall, call_id, with_for_update=True)
        line.status = status
        line.error = error[:1000]
        line.duration_ms = int((time.perf_counter() - started) * 1000)
        if status == "released":
            line.settled_at = utcnow()
        if not line.local:
            await journal.append_event(
                db, branch, "budget.blocked" if status == "unknown" else "budget.updated",
                {"call_id": call_id, "status": status, "reason": error[:300],
                 "reserved": ledger.fmt(line.reserved)
                 if status == "unknown" else "0",
                 "message": ("Coût inconnu : réservation maintenue jusqu'au rapprochement"
                             if status == "unknown" else "Réservation libérée (non facturé)")},
                run_id=ctx.run_id, task_id=ctx.task_id)
        await db.commit()


async def _settle_success(factory, ctx: TaskContext, call_id: str, provider: Provider,
                          reply: ProviderReply, started: float) -> dict:
    async with factory() as db:
        branch = await journal.lock_branch(db, ctx.branch_id, ctx.tenant_id)
        line = await db.get(ModelCall, call_id, with_for_update=True)
        line.duration_ms = int((time.perf_counter() - started) * 1000)
        line.provider_request_id = reply.request_id
        line.raw_usage = reply.usage
        line.response = reply.output
        if line.local:
            line.status = "settled"
            line.computed = ledger.ZERO
            line.quantities = {}
            line.settled_at = utcnow()
            await db.commit()
            return reply.output

        quantities = provider.normalize(reply.usage) if reply.usage is not None else None
        rate = (await db.execute(select(ModelRate).where(ModelRate.rate_id == line.rate_id))
                ).scalar_one()
        cost = price(rate, quantities) if quantities is not None else None
        if cost is None:
            line.status = "unknown"
            line.quantities = quantities
            line.error = "usage missing or unmapped billable category"
            await journal.append_event(
                db, branch, "budget.blocked",
                {"call_id": call_id, "status": "unknown", "reason": "unknown_usage",
                 "reserved": ledger.fmt(line.reserved),
                 "message": "Usage absent ou non tarifé : réservation maintenue"},
                run_id=ctx.run_id, task_id=ctx.task_id)
            await db.commit()
            # The answer is kept: once reconciled, a resumed task replays it.
            raise _blocked("unknown_usage", "provider usage missing or unmapped",
                           {"call_id": call_id})

        line.status = "settled"
        line.quantities = quantities
        line.computed = cost
        line.settled_at = utcnow()
        scopes = await ledger.charged_scopes(db, line)
        overrun = cost > line.reserved
        if overrun:
            for scope in scopes:
                scope.blocked_reason = scope.blocked_reason or "overrun"
        await db.flush()
        usages = [await ledger.usage(db, scope) for scope in scopes]
        await journal.append_event(
            db, branch, "budget.blocked" if overrun else "budget.updated",
            {"call_id": call_id, "status": "settled", "computed": ledger.fmt(cost),
             "reserved": ledger.fmt(line.reserved), "overrun": overrun,
             "scopes": [u.wire() for u in usages],
             **({"message": "Dépassement de la borne : nouveaux appels bloqués"}
                if overrun else {})},
            run_id=ctx.run_id, task_id=ctx.task_id)
        await db.commit()
        return reply.output
