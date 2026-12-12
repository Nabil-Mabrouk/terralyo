"""CPU work in a separate, killable process.

The executor's event loop must stay responsive (lease renewal, cancel polling,
supervisor) while a long computation runs, and a cancel or timeout must really
stop the computation: work runs in a `spawn` child process that is killed when
the awaiting coroutine is cancelled. The child talks through a Pipe:
("progress", payload) messages, then ("done", result) or ("error", text).

This module stays dependency-light: the child re-imports it on spawn.
"""

import asyncio
import contextlib
import hashlib
import multiprocessing
import time
from typing import Any, Awaitable, Callable

CHUNK = 20_000  # sha256 rounds between two progress checks in the child


def sha_chain(conn, seed: str, total: int, start: int, state_hex: str | None,
              silent: bool, report_every_s: float) -> None:
    """Iterated SHA-256 (deterministic, resumable): h_{i+1} = sha256(h_i).

    Reports (fraction, i, state) every `report_every_s` unless silent. A
    silent child computes without emitting anything, like a long Blender bake.
    """
    try:
        digest = bytes.fromhex(state_hex) if state_hex else hashlib.sha256(seed.encode()).digest()
        i = start
        last = time.monotonic()
        while i < total:
            for _ in range(min(CHUNK, total - i)):
                digest = hashlib.sha256(digest).digest()
            i = min(total, i + CHUNK)
            now = time.monotonic()
            if not silent and now - last >= report_every_s:
                conn.send(("progress", {"fraction": i / total, "i": i, "state": digest.hex()}))
                last = now
        conn.send(("done", {"iterations": i, "digest": digest.hex()}))
    except BaseException as exc:  # noqa: BLE001 — report, then exit non-zero
        with contextlib.suppress(Exception):
            conn.send(("error", f"{type(exc).__name__}: {exc}"))
        raise
    finally:
        conn.close()


def sha_chain_local(seed: str, total: int) -> str:
    """Same computation in-process (tests: verify a resumed result)."""
    digest = hashlib.sha256(seed.encode()).digest()
    for _ in range(total):
        digest = hashlib.sha256(digest).digest()
    return digest.hex()


def calibrate(seconds: float) -> int:
    """Rounds of sha256 this machine does in about `seconds` (>= 1 chunk)."""
    digest = b"\0" * 32
    count = 0
    started = time.perf_counter()
    while time.perf_counter() - started < 0.1:
        for _ in range(2_000):
            digest = hashlib.sha256(digest).digest()
        count += 2_000
    rate = count / max(1e-6, time.perf_counter() - started)
    return max(CHUNK, int(rate * seconds))


def _ready(conn) -> bool:
    """poll() that treats a closed pipe as 'nothing more' (Windows raises)."""
    try:
        return conn.poll()
    except (BrokenPipeError, EOFError, OSError):
        return False


async def run_in_process(target: Callable[..., None], args: tuple,
                         on_message: Callable[[str, Any], Awaitable[None]] | None = None,
                         poll_seconds: float = 0.05) -> Any:
    """Run `target(conn, *args)` in a spawned process; kill it if cancelled."""
    ctx = multiprocessing.get_context("spawn")
    parent, child = ctx.Pipe(duplex=False)
    process = ctx.Process(target=target, args=(child, *args), daemon=True)
    process.start()
    child.close()
    result: Any = None
    error: str | None = None
    finished = False

    async def drain() -> None:
        nonlocal result, error, finished
        while not finished and not error and _ready(parent):
            try:
                kind, payload = parent.recv()
            except (EOFError, OSError):
                return
            if kind == "done":
                result, finished = payload, True
            elif kind == "error":
                error = payload
            elif on_message is not None:
                await on_message(kind, payload)

    try:
        while not finished and not error:
            await drain()
            if finished or error:
                break
            if not process.is_alive():
                await drain()  # messages written just before the exit
                break
            await asyncio.sleep(poll_seconds)
        await asyncio.to_thread(process.join, 5)
    except asyncio.CancelledError:
        process.kill()
        await asyncio.to_thread(process.join, 5)
        raise
    finally:
        if process.is_alive():
            process.kill()
            process.join(5)
        parent.close()
    if error:
        raise RuntimeError(f"cpu process failed: {error}")
    if not finished:
        raise RuntimeError(f"cpu process exited without result (code {process.exitcode})")
    return result
