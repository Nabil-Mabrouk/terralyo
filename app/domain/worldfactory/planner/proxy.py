"""Fleet llm-proxy adapter (M7): the only paid model path, behind the gateway.

The chassis forbids provider keys in the project (AGENTS.md). The operator sets
LLM_PROXY_URL and LLM_PROXY_TOKEN (a per-project key with its own budget and
allowed models). This module:
- lists the allowed models (`GET /v1/models`, the source of truth);
- reads their prices from the proxy (`GET /v1/model/info`) into dated rate
  cards (wf_model_rates); a model without a published price has no rate, so
  the gateway refuses it (fail closed, never a guessed price);
- reads the key's spend and budget (`GET /key/info`);
- calls `POST /v1/chat/completions` with a JSON schema response format.
The proxy refusing for budget (HTTP 400 `budget_exceeded`) or any 4xx happens
before billable work: the reservation is released and the task stops cleanly.
"""

import hashlib
import json
import os
from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.worldfactory.gateway import ModelRequest, ProviderReply, ProviderUnbilledError
from app.domain.worldfactory.models import ModelRate, utcnow

PROVIDER = "llm-proxy"
RATE_SOURCE = "llm-proxy GET /v1/model/info"
# Test hook: an httpx transport (MockTransport) replaces the network.
transport: httpx.AsyncBaseTransport | None = None


def configured() -> bool:
    return bool(os.environ.get("LLM_PROXY_URL") and os.environ.get("LLM_PROXY_TOKEN"))


def _client(timeout: float = 30.0) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=os.environ["LLM_PROXY_URL"].rstrip("/"),
        headers={"Authorization": f"Bearer {os.environ['LLM_PROXY_TOKEN']}"},
        timeout=timeout, transport=transport, follow_redirects=False)


class LLMProxyProvider:
    name = PROVIDER
    local = False
    account = "llm-proxy"

    def __init__(self) -> None:
        self.calls = 0

    async def invoke(self, request: ModelRequest) -> ProviderReply:
        self.calls += 1
        body = {
            "model": request.model,
            "messages": request.payload["messages"],
            "max_tokens": int(request.max_units.get("output", 1000)),
            "temperature": 0,
        }
        schema = request.payload.get("json_schema")
        if schema:
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": request.payload.get("schema_name", "answer"), "schema": schema}}
        async with _client() as client:
            response = await client.post("/v1/chat/completions", json=body)
        if 400 <= response.status_code < 500:
            text = response.text[:500]
            reason = "budget_exceeded" if "budget" in text.lower() else f"http_{response.status_code}"
            # Refused by the proxy before reaching a provider: nothing was billed.
            raise ProviderUnbilledError(f"llm-proxy {reason}: {text}")
        response.raise_for_status()  # 5xx: billing unknown -> gateway marks `unknown`
        data = response.json()
        choice = (data.get("choices") or [{}])[0]
        content = (choice.get("message") or {}).get("content") or ""
        return ProviderReply(
            output={"text": content, "model": data.get("model"),
                    "finish_reason": choice.get("finish_reason")},
            usage=data.get("usage"), request_id=data.get("id"))

    def normalize(self, usage: dict) -> dict[str, int] | None:
        """OpenAI-shaped usage -> disjoint billing buckets; None if a billable
        category has no bucket (cost unknown, never 0)."""
        if not isinstance(usage, dict) or "prompt_tokens" not in usage:
            return None
        details = usage.get("prompt_tokens_details") or {}
        cached = int(details.get("cached_tokens") or usage.get("cache_read_input_tokens") or 0)
        if int(usage.get("cache_creation_input_tokens") or 0) > 0:
            return None  # cache writes are priced differently: not mapped
        prompt = int(usage.get("prompt_tokens") or 0)
        return {"input_uncached": max(prompt - cached, 0), "input_cached": cached,
                "output": int(usage.get("completion_tokens") or 0)}


async def list_models() -> list[str]:
    async with _client(15.0) as client:
        response = await client.get("/v1/models")
    response.raise_for_status()
    return sorted(m["id"] for m in response.json().get("data", []) if m.get("id"))


async def key_info() -> dict | None:
    async with _client(15.0) as client:
        response = await client.get("/key/info")
    if response.status_code != 200:
        return None
    info = response.json().get("info") or {}
    return {"spend": info.get("spend"), "max_budget": info.get("max_budget"),
            "budget_reset_at": info.get("budget_reset_at")}


def _prices(info: dict) -> dict[str, str] | None:
    """Per-token prices published by the proxy, or None if incomplete."""
    i, o = info.get("input_cost_per_token"), info.get("output_cost_per_token")
    if not isinstance(i, (int, float)) or not isinstance(o, (int, float)) or i < 0 or o < 0:
        return None
    cached = info.get("cache_read_input_token_cost")
    return {"input_uncached": format(Decimal(str(i)), "f"),
            "input_cached": format(Decimal(str(cached if isinstance(cached, (int, float))
                                                else i)), "f"),
            "output": format(Decimal(str(o)), "f")}


async def sync_rates(db: AsyncSession, models: list[str]) -> dict[str, dict | None]:
    """Dated rate cards from the proxy's published prices (caller commits)."""
    async with _client(15.0) as client:
        response = await client.get("/v1/model/info")
    published: dict[str, dict] = {}
    if response.status_code == 200:
        for item in response.json().get("data", []):
            name = item.get("model_name")
            prices = _prices(item.get("model_info") or {})
            if name in models and prices:
                published[name] = prices
    now = utcnow()
    out: dict[str, dict | None] = {}
    for model in models:
        prices = published.get(model)
        current = (await db.execute(select(ModelRate).where(
            ModelRate.provider == PROVIDER, ModelRate.model == model,
            ModelRate.effective_to.is_(None)))).scalars().all()
        if prices is None:
            out[model] = None
            continue
        if any(r.unit_prices == prices for r in current):
            out[model] = prices
            continue
        for rate in current:
            rate.effective_to = now
        digest = hashlib.sha256(json.dumps(prices, sort_keys=True).encode()).hexdigest()[:10]
        db.add(ModelRate(rate_id=f"{PROVIDER}/{model}/{now:%Y%m%d}-{digest}", provider=PROVIDER,
                         model=model, currency="USD", unit_prices=prices, effective_from=now,
                         source_url=RATE_SOURCE, retrieved_at=now, synthetic=False))
        out[model] = prices
    return out


async def status(db: AsyncSession) -> dict:
    """What the studio shows about the AI: configured, models, prices, key budget."""
    if not configured():
        return {"configured": False, "models": [], "key": None,
                "message": "llm-proxy non configuré (LLM_PROXY_URL / LLM_PROXY_TOKEN)"}
    try:
        models = await list_models()
        rates = await sync_rates(db, models)
        key = await key_info()
    except httpx.HTTPError as exc:
        return {"configured": True, "reachable": False, "models": [], "key": None,
                "message": f"llm-proxy injoignable : {type(exc).__name__}"}
    return {"configured": True, "reachable": True, "key": key,
            "models": [{"id": m, "priced": rates.get(m) is not None, "unit_prices": rates.get(m)}
                       for m in models]}
