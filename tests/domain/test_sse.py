"""SSE over a real HTTP server (AT-04): live stream, Last-Event-ID resume,
no loss/duplication, resync on invalid cursor, auth required."""

import asyncio
import json
import socket

import httpx
import pytest
import uvicorn

from app.core.main import app
from tests.domain.conftest import PROMPT_BODY, drain_worker, make_user

pytestmark = pytest.mark.anyio


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
async def server(fresh_db):
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off")
    srv = uvicorn.Server(config)
    task = asyncio.create_task(srv.serve())
    while not srv.started:
        await asyncio.sleep(0.01)
    yield f"http://127.0.0.1:{port}"
    srv.should_exit = True
    await task


async def read_sse(client, url, headers, *, until_seq=None, max_frames=200, timeout=10.0):
    """Collect parsed frames until `until_seq` is reached or the stream ends."""
    frames = []
    async with asyncio.timeout(timeout):
        async with client.stream("GET", url, headers=headers) as response:
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")
            block: dict[str, str] = {}
            async for line in response.aiter_lines():
                if line == "":
                    if "data" in block:
                        frames.append({"id": block.get("id"), "event": block.get("event"),
                                       "data": json.loads(block["data"])})
                        if until_seq is not None and frames[-1]["data"].get("sequence") == until_seq:
                            return frames
                    block = {}
                    if len(frames) >= max_frames:
                        return frames
                    continue
                if line.startswith(":"):
                    continue
                field, _, value = line.partition(": ")
                block[field] = value
    return frames


async def test_stream_resume_and_resync(server):
    _, headers = await make_user("a@test.dev")
    async with httpx.AsyncClient(base_url=server, timeout=10) as client:
        ids = (await client.post("/api/wf/v1/worlds", json=PROMPT_BODY,
                                 headers={**headers, "Idempotency-Key": "s1"})).json()
        events_url = ids["urls"]["events"]
        assert (await client.get(events_url)).status_code == 401

        # Produce the whole run while no browser is connected (the supervisor
        # never depends on a client), then read live from the start.
        await drain_worker()
        snap = (await client.get(ids["urls"]["snapshot"], headers=headers)).json()
        head = snap["event_watermark"]
        frames = await read_sse(client, f"{events_url}?after=0", headers, until_seq=head)
        seqs = [f["data"]["sequence"] for f in frames]
        assert seqs == list(range(1, head + 1))
        assert all(f["event"] == "world" and f["id"] == str(f["data"]["sequence"])
                   for f in frames)

        # Disconnect after seq 5, reconnect with Last-Event-ID: no gap, no duplicate.
        resumed = await read_sse(client, f"{events_url}?after=0",
                                 {**headers, "Last-Event-ID": "5"}, until_seq=head)
        assert [f["data"]["sequence"] for f in resumed] == list(range(6, head + 1))

        # Cursor beyond the head -> control resync_required, stream closes.
        bad = await read_sse(client, f"{events_url}?after={head + 10}", headers)
        assert bad == [{"id": None, "event": "control",
                        "data": {"type": "resync_required", "reason": "invalid cursor",
                                 "watermark": head}}]


async def test_live_delivery_while_connected(server):
    _, headers = await make_user("a@test.dev")
    async with httpx.AsyncClient(base_url=server, timeout=10) as client:
        ids = (await client.post("/api/wf/v1/worlds", json=PROMPT_BODY,
                                 headers={**headers, "Idempotency-Key": "s2"})).json()
        reader = asyncio.create_task(
            read_sse(client, f"{ids['urls']['events']}?after=2", headers, max_frames=4))
        await asyncio.sleep(0.2)  # subscribed before any work happens
        await drain_worker()
        frames = await reader
        assert [f["data"]["type"] for f in frames][:2] == ["task.started", "revision.committed"]
