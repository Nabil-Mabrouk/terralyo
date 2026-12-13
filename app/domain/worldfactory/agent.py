"""World Factory remote agent (M5): Blender and browser worker on a PC.

Runs on the creator's machine, never on the VPS. It only makes OUTBOUND
HTTPS calls to the API: claim a task, heartbeat, upload artifacts, complete.

    set WF_AGENT_TOKEN=wfw_...           (from the studio, shown once)
    set WF_BLENDER_PATH=C:\\...\\blender.exe  (pinned Blender 4.5.17 LTS)
    python -m app.domain.worldfactory.agent --api https://api.terralyo.gitsky.com \\
        --app https://terralyo.gitsky.com --name pc --capabilities blender,browser

Security:
- the token is read from the environment only (never argv, never logged);
- Blender runs only the approved script bundle of this checkout; the agent
  refuses the blender capability if its bundle hash differs from the
  approved one (the server re-checks every result);
- the browser opens the app's /wf-capture page; requests to the API are
  intercepted and authenticated HERE (the token never reaches page JS); any
  other API call from the page is aborted;
- nothing identifying the machine is sent (no hostname): the agent name is
  the label you choose; the GPU string is reported with perf results only.

Requirements (agent only, not the server image): see agent_requirements.txt.
"""

import argparse
import asyncio
import hashlib
import logging
import math
import os
import re
import signal
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

from app.domain.worldfactory.blender import registry

log = logging.getLogger("wf.agent")
AGENT_VERSION = "1.0.0"
REMOTE = "/api/wf/v1/remote"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,23}$")


class Lost(Exception):
    """The lease is gone (cancelled, expired or taken over): stop the work."""


class Agent:
    def __init__(self, api: str, app: str, name: str, capabilities: list[str], token: str, *,
                 headless: bool, channel: str | None, once: bool):
        self.api = api.rstrip("/")
        self.app = app.rstrip("/")
        self.name = name
        self.capabilities = capabilities
        self.headless = headless
        self.channel = channel
        self.once = once
        self.client = httpx.AsyncClient(
            base_url=self.api, timeout=httpx.Timeout(60.0, connect=15.0),
            headers={"Authorization": f"Bearer {token}", "X-WF-Agent": name,
                     "User-Agent": f"terralyo-wf-agent/{AGENT_VERSION}"})
        self.stopping = asyncio.Event()
        self.versions = {"agent": AGENT_VERSION}

    # ------------------------------------------------------------ protocol

    async def call(self, method: str, path: str, **kwargs) -> httpx.Response:
        response = await self.client.request(method, path, **kwargs)
        if response.status_code == 401:
            raise SystemExit("jeton refusé (révoqué, expiré ou invalide) : arrêt de l'agent")
        return response

    async def heartbeat(self, task: dict, message: str | None = None,
                        fraction: float | None = None) -> str:
        body = {"fence": task["fence"]}
        if message:
            body.update({"message": message[:200], "fraction": fraction})
        response = await self.call("POST", f"{REMOTE}/tasks/{task['task_id']}/heartbeat", json=body)
        response.raise_for_status()
        return response.json()["state"]

    async def upload(self, task: dict, name: str, data: bytes, media_type: str) -> dict:
        response = await self.call(
            "PUT", f"{REMOTE}/tasks/{task['task_id']}/artifacts/{name}",
            params={"fence": task["fence"]}, content=data,
            headers={"Content-Type": media_type,
                     "X-Content-SHA256": hashlib.sha256(data).hexdigest()})
        if response.status_code == 409:
            raise Lost(response.text[:200])
        response.raise_for_status()
        return response.json()

    async def complete(self, task: dict, report: dict, seconds: float) -> dict:
        response = await self.call(
            "POST", f"{REMOTE}/tasks/{task['task_id']}/complete",
            json={"fence": task["fence"], "report": report, "seconds": round(seconds, 2),
                  "versions": self.versions})
        response.raise_for_status()
        return response.json()

    async def fail(self, task: dict, error: str, retryable: bool) -> None:
        try:
            await self.call("POST", f"{REMOTE}/tasks/{task['task_id']}/fail",
                            json={"fence": task["fence"], "error": error[:2000],
                                  "retryable": retryable})
        except httpx.HTTPError:
            log.warning("could not report the failure; the lease will expire")

    # ---------------------------------------------------------------- loop

    async def detect(self) -> None:
        if "blender" in self.capabilities:
            try:
                registry.check_bundle()
                from app.domain.worldfactory.blender import runner

                self.versions["blender"] = await runner.blender_version()
                self.versions["bundle_sha256"] = registry.bundle_sha256()
            except Exception as exc:  # noqa: BLE001 — report and drop the capability
                log.error("capacité blender désactivée : %s", exc)
                self.capabilities = [c for c in self.capabilities if c != "blender"]
        if "browser" in self.capabilities:
            try:
                import playwright

                self.versions["playwright"] = getattr(playwright, "__version__", "?")
            except ImportError:
                log.error("capacité browser désactivée : pip install -r "
                          "app/domain/worldfactory/agent_requirements.txt")
                self.capabilities = [c for c in self.capabilities if c != "browser"]
        if not self.capabilities:
            raise SystemExit("aucune capacité utilisable")

    async def run(self) -> None:
        await self.detect()
        log.info("agent %s prêt : %s", self.name, ", ".join(self.capabilities))
        idle = 3.0
        while not self.stopping.is_set():
            try:
                response = await self.call("POST", f"{REMOTE}/claim", json={
                    "capabilities": self.capabilities, "versions": self.versions})
            except httpx.HTTPError as exc:
                log.warning("API injoignable (%s) ; nouvel essai", type(exc).__name__)
                await self.sleep(min(60.0, idle * 2))
                continue
            if response.status_code == 204:
                if self.once:
                    return
                await self.sleep(idle)
                idle = min(15.0, idle * 1.3)
                continue
            response.raise_for_status()
            idle = 3.0
            await self.execute(response.json())
            if self.once:
                return

    async def sleep(self, seconds: float) -> None:
        try:
            await asyncio.wait_for(self.stopping.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            pass

    async def execute(self, task: dict) -> None:
        spec = task["spec"]
        log.info("tâche %s : %s", task["task_id"][:8], task["title"])
        progress = {"message": None, "fraction": None}
        work = asyncio.ensure_future(self.dispatch(task, spec, progress))
        interval = max(5.0, task["lease_seconds"] / 3)
        try:
            while True:
                done, _ = await asyncio.wait({work}, timeout=interval)
                if done:
                    break
                state = await self.heartbeat(task, progress["message"], progress["fraction"])
                progress["message"] = None
                if state in ("cancel", "lost"):
                    work.cancel()
                    log.warning("tâche %s : %s", task["task_id"][:8], state)
                    return
            report, seconds = work.result()
            result = await self.complete(task, report, seconds)
            log.info("tâche %s : %s", task["task_id"][:8], result.get("status"))
        except Lost as exc:
            log.warning("bail perdu : %s", exc)
        except asyncio.CancelledError:
            work.cancel()
            await self.fail(task, "agent arrêté", retryable=True)
            raise
        except Exception as exc:  # noqa: BLE001 — report every failure to the server
            work.cancel()
            retryable = getattr(exc, "retryable", isinstance(exc, (httpx.HTTPError, TimeoutError)))
            log.exception("tâche %s en échec", task["task_id"][:8])
            await self.fail(task, f"{type(exc).__name__}: {exc}", retryable=bool(retryable))

    async def dispatch(self, task: dict, spec: dict, progress: dict) -> tuple[dict, float]:
        if spec["kind"] == "blender":
            return await self.blender(task, spec, progress)
        if spec["kind"] in ("capture", "perf"):
            return await self.browser(task, spec, progress)
        raise ValueError(f"job inconnu : {spec['kind']}")

    # -------------------------------------------------------------- blender

    async def blender(self, task: dict, spec: dict, progress: dict) -> tuple[dict, float]:
        from app.domain.worldfactory.blender import runner

        if spec["bundle_sha256"] != self.versions.get("bundle_sha256"):
            raise ValueError("le serveur attend un autre bundle de scripts (mettez à jour le dépôt)")

        async def on_progress(fraction: float, message: str) -> None:
            progress.update(message=message, fraction=fraction)

        with tempfile.TemporaryDirectory(prefix="wf-agent-") as tmp:
            result = await runner.run(spec["script"], spec["params"], Path(tmp),
                                      timeout_s=max(30, spec["timeout_s"] - 20),
                                      on_progress=on_progress)
            for name, output in sorted(result.outputs.items()):
                progress.update(message=f"envoi {name}", fraction=None)
                await self.upload(task, name, output.path.read_bytes(), output.media_type)
        self.versions.update(result.versions)
        return result.report, result.seconds

    # -------------------------------------------------------------- browser

    async def browser(self, task: dict, spec: dict, progress: dict) -> tuple[dict, float]:
        from playwright.async_api import async_playwright

        started = time.perf_counter()
        api_host = urlparse(self.api).netloc
        prefix = f"{REMOTE}/tasks/{task['task_id']}/"
        errors: list[str] = []
        loaded = {"bytes": 0}
        aborted: set[str] = set()
        perf = spec["kind"] == "perf"

        def on_console(message) -> None:
            # Requests the agent itself refused (the chassis app's own API
            # calls) are not rendering errors of the scene.
            url = (message.location or {}).get("url", "")
            if message.type == "error" and url not in aborted \
                    and not message.text.startswith("Failed to load resource"):
                errors.append(message.text[:300])

        async def intercept(route, request):
            url = urlparse(request.url)
            if url.netloc != api_host:
                await route.continue_()
                return
            if request.method != "GET" or not url.path.startswith(prefix):
                aborted.add(request.url)
                await route.abort()  # the page gets no other API access
                return
            response = await self.client.get(url.path + (f"?{url.query}" if url.query else ""))
            body = response.content
            if url.path.startswith(prefix + "blobs/"):
                loaded["bytes"] += len(body)
            await route.fulfill(status=response.status_code, body=body, headers={
                "Content-Type": response.headers.get("content-type", "application/octet-stream"),
                "Access-Control-Allow-Origin": "*", "Cache-Control": "no-store"})

        async with async_playwright() as pw:
            launch = {"headless": self.headless and not perf,
                      "args": ["--ignore-gpu-blocklist", "--enable-gpu-rasterization",
                               # a window behind others must not be throttled
                               "--disable-backgrounding-occluded-windows",
                               "--disable-renderer-backgrounding",
                               "--disable-background-timer-throttling",
                               "--disable-features=CalculateNativeWinOcclusion"]}
            try:
                browser = await pw.chromium.launch(channel=self.channel, **launch) \
                    if self.channel else await pw.chromium.launch(**launch)
            except Exception:  # noqa: BLE001 — fall back to the bundled Chromium
                browser = await pw.chromium.launch(**launch)
            self.versions["browser"] = f"{browser.browser_type.name} {browser.version}"
            context = await browser.new_context(
                viewport={"width": spec["width"], "height": spec["height"]},
                device_scale_factor=1, service_workers="block")
            page = await context.new_page()
            page.on("console", on_console)
            page.on("requestfailed", lambda r: None if r.url in aborted
                    else errors.append(f"échec de chargement : {urlparse(r.url).path[:120]}"))
            page.on("pageerror", lambda e: errors.append(str(e)[:300]))
            await page.route("**/*", intercept)
            progress.update(message="chargement de la scène", fraction=0.05)
            await page.goto(f"{self.app}/wf-capture?task={task['task_id']}&fence={task['fence']}",
                            wait_until="domcontentloaded")
            await page.wait_for_function(
                "window.__wfCapture && (window.__wfCapture.ready || window.__wfCapture.error)",
                timeout=240_000)
            failure = await page.evaluate("window.__wfCapture.error")
            if failure:
                raise RuntimeError(f"page de capture : {failure}")
            revision_id = await page.evaluate("window.__wfCapture.revisionId")
            if perf:
                report = await self.measure(page, spec, progress)
            else:
                views = []
                for index, camera in enumerate(spec["cameras"]):
                    progress.update(message=f"vue {camera['name']}",
                                    fraction=0.1 + 0.8 * index / len(spec["cameras"]))
                    stats = await page.evaluate("c => window.__wfCapture.view(c)", camera)
                    shot = await page.screenshot(type="jpeg", quality=85)
                    name = f"{camera['name']}.jpg"
                    await self.upload(task, name, shot, "image/jpeg")
                    views.append({"name": camera["name"], "file": name, "stats": stats})
                report = {"views": views}
            diagnostics = await page.evaluate("window.__wfCapture.diagnostics()")
            await browser.close()
        report.update({"revision_id": revision_id,
                       "missing_materials": diagnostics.get("missing_materials", []),
                       "console_errors": (diagnostics.get("console_errors", []) + errors)[:10],
                       "renderer": diagnostics.get("renderer", {}),
                       "loaded_bytes": loaded["bytes"]})
        if perf:
            report["profile"] = {**diagnostics.get("profile", {}),
                                 "gpu": diagnostics.get("renderer", {}).get("gpu"),
                                 "browser": self.versions["browser"]}
        return report, time.perf_counter() - started

    async def measure(self, page, spec: dict, progress: dict) -> dict:
        passes = []
        for index in range(spec["passes"]):
            progress.update(message=f"passe {index + 1}/{spec['passes']}",
                            fraction=0.1 + 0.85 * index / spec["passes"])
            await page.bring_to_front()
            data = await page.evaluate("j => window.__wfCapture.perf(j)", {
                "path": spec["path"], "warmup_s": spec["warmup_s"],
                "duration_s": spec["duration_s"]})
            stats = frame_stats(data["frame_ms"])
            stats["hidden_s"] = round(float(data.get("hidden_ms") or 0) / 1000, 2)
            passes.append(stats)
        return {"passes": passes}


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    k = (len(ordered) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def frame_stats(frame_ms: list[float]) -> dict:
    """FPS figures from per-frame times (ms): average, percentiles, 1 % low."""
    times = [t for t in frame_ms if t > 0]
    if not times:
        return {"frames": 0, "avg_fps": 0.0, "p95_ms": 0.0, "low1_fps": 0.0}
    total = sum(times)
    worst = sorted(times, reverse=True)[:max(1, len(times) // 100)]
    return {"frames": len(times), "duration_s": round(total / 1000, 2),
            "avg_fps": round(1000 * len(times) / total, 2),
            "p50_ms": round(percentile(times, 0.50), 2),
            "p95_ms": round(percentile(times, 0.95), 2),
            "p99_ms": round(percentile(times, 0.99), 2),
            "low1_fps": round(1000 / (sum(worst) / len(worst)), 2),
            "max_ms": round(max(times), 2)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agent World Factory (Blender + navigateur)")
    parser.add_argument("--api", required=True, help="URL de l'API (https://api.…)")
    parser.add_argument("--app", help="URL du site (page /wf-capture) ; requis pour browser")
    parser.add_argument("--name", default="pc", help="libellé de l'agent (a-z, 0-9, -)")
    parser.add_argument("--capabilities", default="blender,browser")
    parser.add_argument("--channel", default="msedge",
                        help="navigateur système (msedge, chrome) ; vide = Chromium de Playwright")
    parser.add_argument("--headless", action="store_true",
                        help="captures sans fenêtre (la mesure de perf reste avec fenêtre)")
    parser.add_argument("--once", action="store_true", help="traite au plus une tâche puis quitte")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    token = os.environ.get("WF_AGENT_TOKEN", "")
    if not token.startswith("wfw_"):
        print("WF_AGENT_TOKEN manquant (créez un jeton dans le studio)", file=sys.stderr)
        return 2
    if not NAME_RE.match(args.name):
        print("--name : a-z, 0-9 et tirets, 24 caractères max", file=sys.stderr)
        return 2
    capabilities = [c.strip() for c in args.capabilities.split(",") if c.strip()]
    if "browser" in capabilities and not args.app:
        print("--app est requis pour la capacité browser", file=sys.stderr)
        return 2
    if urlparse(args.api).scheme != "https" and urlparse(args.api).hostname not in (
            "127.0.0.1", "localhost"):
        print("l'API doit être en HTTPS (sauf en local)", file=sys.stderr)
        return 2
    agent = Agent(args.api, args.app or "", args.name, capabilities, token,
                  headless=args.headless, channel=args.channel or None, once=args.once)

    async def runner() -> None:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, agent.stopping.set)
            except (NotImplementedError, RuntimeError):
                pass  # Windows: Ctrl+C raises KeyboardInterrupt (task reported as failed)
        try:
            await agent.run()
        finally:
            await agent.client.aclose()

    try:
        asyncio.run(runner())
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

