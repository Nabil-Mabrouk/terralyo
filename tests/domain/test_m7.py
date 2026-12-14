"""M7 — agent runtime: skill registry (D033), prompt -> brief -> plan (D034).

No network and no real spending: the fleet llm-proxy runs on an
httpx.MockTransport that copies its OpenAI-compatible / LiteLLM formats.
"""

import json
import uuid
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.domain.worldfactory import gateway, protocol
from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.generators import greybox
from app.domain.worldfactory.models import ModelCall, ModelRate, Task, World
from app.domain.worldfactory.planner import brief as briefs
from app.domain.worldfactory.planner import proxy, skills
from tests.domain.conftest import drain_worker, make_user

pytestmark = pytest.mark.anyio

MODEL = "claude-test-model"
PRICES = {"input_cost_per_token": 3e-06, "output_cost_per_token": 1.5e-05,
          "cache_read_input_token_cost": 3e-07}
GOOD_BRIEF = {
    "summary": "6 bâtiments de 3 étages, toits plats, enduits brique et crème, au coucher du soleil",
    "building_count": 6, "floors": {"min": 3, "max": 3}, "roof": "flat",
    "palette": ["brick", "cream"], "time_of_day": "sunset",
    "unsupported": ["La mer : pas encore gérée par le générateur"],
    "assumptions": ["Rue unique nord–sud"],
}


class FakeProxy:
    """LiteLLM-shaped proxy: /v1/models, /v1/model/info, /key/info, chat completions."""

    def __init__(self):
        self.replies: list[httpx.Response] = []
        self.requests: list[dict] = []
        self.prices = {MODEL: PRICES}

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer sk-test-project"
        path = request.url.path
        if path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": MODEL}, {"id": "unpriced-model"}]})
        if path == "/v1/model/info":
            return httpx.Response(200, json={"data": [
                {"model_name": name, "model_info": info} for name, info in self.prices.items()]})
        if path == "/key/info":
            return httpx.Response(200, json={"info": {"spend": 0.12, "max_budget": 20.0}})
        if path == "/v1/chat/completions":
            self.requests.append(json.loads(request.content))
            return self.replies.pop(0)
        return httpx.Response(404)


def completion(content: str, prompt_tokens=900, completion_tokens=150) -> httpx.Response:
    return httpx.Response(200, json={
        "id": f"chatcmpl-{uuid.uuid4().hex[:8]}", "model": MODEL,
        "choices": [{"message": {"role": "assistant", "content": content},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
                  "total_tokens": prompt_tokens + completion_tokens,
                  "prompt_tokens_details": {"cached_tokens": 0}}})


@pytest.fixture
def llm(monkeypatch):
    fake = FakeProxy()
    monkeypatch.setenv("LLM_PROXY_URL", "http://llm-proxy:4000")
    monkeypatch.setenv("LLM_PROXY_TOKEN", "sk-test-project")
    monkeypatch.setattr(proxy, "transport", httpx.MockTransport(fake.handler))
    gateway.reset_registry()
    yield fake
    gateway.reset_registry()


def body(prompt: str, **extra) -> dict:
    return {"mode": "prompt", "prompt": prompt, "interpret": True, "seed": 4242,
            "budget": {"mode": "LOCAL_ONLY", "currency": "USD", "maximum": "0"}, **extra}


def paid(prompt: str, cap="0.50") -> dict:
    return body(prompt, model=MODEL,
                budget={"mode": "HYBRID_CAPPED", "currency": "USD", "maximum": cap})


async def create(client, headers, payload) -> httpx.Response:
    return await client.post("/api/wf/v1/worlds", json=payload,
                             headers={**headers, "Idempotency-Key": str(uuid.uuid4())})


async def build(client, headers, payload) -> tuple[dict, dict[str, Task], dict]:
    response = await create(client, headers, payload)
    assert response.status_code == 202, response.text
    ids = response.json()
    await drain_worker()
    async with SessionLocal() as db:
        tasks = {t.key: t for t in (await db.execute(
            select(Task).where(Task.run_id == ids["run_id"]))).scalars().all()}
        world = await db.get(World, ids["world_id"])
        record = dict(world.brief)
    url = f"/api/wf/v1/worlds/{ids['world_id']}/branches/{ids['branch_id']}/snapshot"
    scene = (await client.get(url, headers=headers)).json()
    assert all(t.status == "succeeded" for t in tasks.values()), \
        {k: (t.status, t.error) for k, t in tasks.items()}
    return record, tasks, scene


# ------------------------------------------------------------- local interpreter

def test_local_interpreter_reads_french_and_lists_what_it_cannot_do():
    brief = briefs.interpret_local(
        "Un village de six maisons de trois étages aux toits plats, en brique et crème, "
        "au coucher du soleil, près de la mer")
    briefs.validate(brief)
    assert brief["building_count"] == 6 and brief["floors"] == {"min": 3, "max": 3}
    assert brief["roof"] == "flat" and brief["palette"] == ["cream", "brick"]
    assert brief["time_of_day"] == "sunset"
    assert any("mer" in item for item in brief["unsupported"])


def test_local_interpreter_clamps_and_says_so():
    brief = briefs.interpret_local("20 immeubles de 12 étages la nuit")
    briefs.validate(brief)
    assert brief["building_count"] == 8 and brief["floors"]["max"] == 6
    assert any("20 bâtiments" in u for u in brief["unsupported"])
    assert any("12 étages" in u for u in brief["unsupported"])
    assert any("Nuit" in a for a in brief["assumptions"])
    empty = briefs.interpret_local("quelque chose de joli")
    assert "valeurs par défaut" in empty["summary"]


def test_brief_schema_rejects_inventions():
    with pytest.raises(protocol.ProtocolError):
        briefs.validate({**GOOD_BRIEF, "building_count": 40})
    with pytest.raises(protocol.ProtocolError):
        briefs.validate({**GOOD_BRIEF, "castle": True})
    with pytest.raises(protocol.ProtocolError):
        briefs.validate({**GOOD_BRIEF, "floors": {"min": 5, "max": 2}})


def test_generator_follows_the_brief_and_keeps_the_m1_fixture():
    assert [b.entity_id for b in greybox.layout(7)] == [f"building-{i:03d}" for i in range(1, 6)]
    params = briefs.to_params(GOOD_BRIEF)
    buildings = greybox.layout(7, params)
    assert len(buildings) == 6 and all(b.height == 9.6 for b in buildings)
    assert greybox.stage_roofs(7, params).operations == []  # flat roofs
    colours = {op["entity"]["components"]["palette"]
               for op in greybox.stage_facade_variant(7, params).operations}
    assert colours == {"brick", "cream"}
    # No two buildings overlap, all inside the 100 m square.
    for a in buildings:
        assert abs(a.z) + a.depth / 2 < 50 and abs(a.x) + a.width / 2 < 50
        for b in buildings:
            if a is not b and a.x * b.x > 0:
                assert abs(a.z - b.z) >= (a.depth + b.depth) / 2


# ------------------------------------------------------------------- D033 skills

def test_every_manifest_is_valid_and_paid_models_are_restricted():
    manifests = skills.manifests()
    for manifest in manifests.values():
        protocol.validate("skill-manifest", manifest)
    assert skills.paid_model_allowed("agent.brief")
    assert not skills.paid_model_allowed("greybox.volumes")
    with pytest.raises(Exception) as exc:
        skills.check_plan([{"handler": "shell.exec"}])
    assert getattr(exc.value, "code", "") == "skill_unknown"


async def test_disabled_skill_refuses_the_plan(client, monkeypatch):
    _, headers = await make_user("m7@example.com")
    monkeypatch.setenv("WF_DISABLED_SKILLS", "greybox.roofs")
    get_wf_settings.cache_clear()
    try:
        response = await create(client, headers, body("un village"))
        assert response.status_code == 422 and response.json()["code"] == "skill_disabled"
        listed = (await client.get("/api/wf/v1/skills", headers=headers)).json()["items"]
        assert next(m for m in listed if m["skill"] == "greybox.roofs")["status"] == "disabled"
    finally:
        monkeypatch.delenv("WF_DISABLED_SKILLS")
        get_wf_settings.cache_clear()


# ------------------------------------------------------- prompt -> world (local)

async def test_interpreted_world_local_is_free_and_follows_the_prompt(client):
    _, headers = await make_user("m7@example.com")
    record, tasks, scene = await build(client, headers, body(
        "Six maisons basses en ocre et rose, toits de tuiles, le matin, avec une rivière"))
    assert record["interpreted"] and record["interpreter"]["provider"] == "local-rules"
    assert record["params"]["building_count"] == 6 and record["params"]["roof"] == "gable"
    assert any("rivière" in limit for limit in record["limits"])
    entities = {e["entity_id"]: e for e in scene["entities"]}
    assert len([e for e in entities if e.startswith("building-")]) == 6
    assert scene["environment"]["sun"]["elevation_deg"] == 22.0  # morning
    assert scene["playable"] is True
    async with SessionLocal() as db:
        calls = (await db.execute(select(ModelCall))).scalars().all()
    assert [c.provider for c in calls] == ["local-rules"]
    assert all(c.local and Decimal(str(c.computed or 0)) == 0 for c in calls)


async def test_m1_fixture_is_unchanged_without_interpret(client):
    _, headers = await make_user("m7@example.com")
    payload = body("un village")
    payload.pop("interpret")
    response = await create(client, headers, payload)
    assert response.status_code == 202
    async with SessionLocal() as db:
        tasks = (await db.execute(select(Task).where(
            Task.run_id == response.json()["run_id"]))).scalars().all()
    assert "agent.brief" not in {t.handler for t in tasks}


# -------------------------------------------------------- prompt -> world (paid)

async def test_paid_mode_needs_the_proxy_a_model_and_a_cap(client):
    _, headers = await make_user("m7@example.com")
    response = await create(client, headers, paid("un village"))
    assert response.status_code == 422
    assert response.json()["code"] == "budget_mode_unavailable"


async def test_paid_brief_through_the_gateway_with_a_repair(client, llm):
    _, headers = await make_user("m7@example.com")
    over = await create(client, headers, paid("un village", cap="50"))
    assert over.status_code == 422 and over.json()["code"] == "invalid_budget"
    status = (await client.get("/api/wf/v1/ai/status", headers=headers)).json()
    assert status["configured"] and status["key"]["max_budget"] == 20.0
    priced = {m["id"]: m["priced"] for m in status["models"]}
    assert priced == {MODEL: True, "unpriced-model": False}

    llm.replies = [completion("Voici : {pas du json"), completion(json.dumps(GOOD_BRIEF))]
    record, tasks, scene = await build(client, headers, paid(
        "Six immeubles de trois étages, toits plats, brique et crème, coucher de soleil, "
        "au bord de la mer"))
    assert record["interpreter"] == {"provider": "llm-proxy", "model": MODEL, "paid": True}
    assert [a["ok"] for a in record["attempts"]] == [False, True]
    assert record["params"]["building_count"] == 6
    assert len([e for e in scene["entities"] if e["entity_id"].startswith("building-")]) == 6
    # The prompt is quoted as data; the schema is sent as the response format.
    first = llm.requests[0]
    assert first["response_format"]["type"] == "json_schema"
    assert "<<<" in first["messages"][1]["content"]
    # Two calls, both settled and priced from the proxy's published rates.
    async with SessionLocal() as db:
        calls = (await db.execute(select(ModelCall).where(
            ModelCall.provider == "llm-proxy").order_by(ModelCall.created_at))).scalars().all()
        rate = (await db.execute(select(ModelRate).where(ModelRate.model == MODEL))).scalar_one()
    assert [c.status for c in calls] == ["settled", "settled"]
    expected = (Decimal(900) * Decimal("0.000003") + Decimal(150) * Decimal("0.000015"))
    assert all(Decimal(str(c.computed)) == expected for c in calls)
    assert rate.source_url == proxy.RATE_SOURCE and not rate.synthetic
    costs = (await client.get(f"/api/wf/v1/runs/{tasks['brief'].run_id}/costs",
                              headers=headers)).json()
    assert costs is not None


async def test_proxy_budget_refusal_falls_back_to_local_and_says_so(client, llm):
    _, headers = await make_user("m7@example.com")
    await client.get("/api/wf/v1/ai/status", headers=headers)  # sync rates
    llm.replies = [httpx.Response(400, json={"error": {"message": "Budget has been exceeded: "
                                                       "budget_exceeded"}})]
    record, _, _ = await build(client, headers, paid("cinq maisons ocre"))
    assert record["interpreter"]["provider"] == "local-rules"
    assert any("llm-proxy" in a for a in record["brief"]["assumptions"])
    async with SessionLocal() as db:
        call = (await db.execute(select(ModelCall).where(
            ModelCall.provider == "llm-proxy"))).scalar_one()
    assert call.status == "released" and Decimal(str(call.computed or 0)) == 0


async def test_unpriced_model_is_never_called(client, llm):
    _, headers = await make_user("m7@example.com")
    await client.get("/api/wf/v1/ai/status", headers=headers)
    payload = paid("cinq maisons")
    payload["model"] = "unpriced-model"
    record, _, _ = await build(client, headers, payload)
    assert llm.requests == []  # refused before the call: no rate card
    assert record["interpreter"]["provider"] == "local-rules"
    assert any("rate_missing" in a for a in record["brief"]["assumptions"])


async def test_model_that_never_answers_validly_is_bounded(client, llm):
    _, headers = await make_user("m7@example.com")
    await client.get("/api/wf/v1/ai/status", headers=headers)
    llm.replies = [completion("non") for _ in range(3)]
    record, _, _ = await build(client, headers, paid("cinq maisons"))
    assert len(llm.requests) == 1 + get_wf_settings().agent_max_repairs
    assert record["interpreter"]["provider"] == "local-rules"
    assert any("n'a pas produit de brief valide" in a for a in record["brief"]["assumptions"])
