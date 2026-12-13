"""Headless Blender runner for approved scripts (local worker or PC agent).

`blender -b --factory-startup --disable-autoexec -noaudio --python-exit-code 3
--python <approved script> -- --params <json> --out <dir>`: no user
preferences, no auto-run of scripts embedded in .blend files, no add-ons, a
private config/temp directory, a minimal environment (no tokens or secrets),
a timeout and a kill on cancel. Outputs are checked before anyone uses them:
only files the report lists, plain names inside the output directory, an
allowed extension, a size limit, and GLBs must parse without external URIs.
"""

import asyncio
import contextlib
import json
import os
import re
import shutil
import sys
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

from app.domain.worldfactory.blender import registry
from app.domain.worldfactory.generators.glb import parse_glb

MEDIA_TYPES = {
    ".glb": "model/gltf-binary",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".hdr": "image/vnd.radiance",
    ".blend": "application/x-blender",
}
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,100}$")
MAX_OUTPUT_BYTES = 20 * 1024 * 1024
PROGRESS_RE = re.compile(r"^WF_PROGRESS (\d+(?:\.\d+)?) ?(.*)$")
VERSION_RE = re.compile(r"Blender (\d+\.\d+\.\d+)")

ProgressCallback = Callable[[float, str], Awaitable[None]]


class BlenderError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool = False, log_tail: str = ""):
        super().__init__(message)
        self.retryable = retryable
        self.log_tail = log_tail


@dataclass
class Output:
    name: str
    path: Path
    media_type: str
    size_bytes: int


@dataclass
class BlenderResult:
    report: dict
    outputs: dict[str, Output]
    log_tail: str
    seconds: float
    versions: dict = field(default_factory=dict)


def blender_path() -> str:
    path = os.environ.get("WF_BLENDER_PATH") or shutil.which("blender")
    if not path or not Path(path).is_file():
        raise BlenderError("Blender introuvable (WF_BLENDER_PATH)")
    return path


_VERSION_CACHE: dict[str, str] = {}


async def blender_version(path: str | None = None) -> str:
    path = path or blender_path()
    if path not in _VERSION_CACHE:
        process = await asyncio.create_subprocess_exec(
            path, "-b", "--factory-startup", "--version",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            env=_environment(Path(os.environ.get("TEMP", "/tmp"))))
        out, _ = await asyncio.wait_for(process.communicate(), timeout=120)
        match = VERSION_RE.search(out.decode("utf-8", "replace"))
        if match is None:
            raise BlenderError("version de Blender illisible")
        _VERSION_CACHE[path] = match.group(1)
    return _VERSION_CACHE[path]


def _environment(workdir: Path) -> dict[str, str]:
    """Minimal environment: nothing from the worker's own (tokens, proxies, keys)."""
    env = {
        "PATH": os.pathsep.join(p for p in (os.environ.get("SYSTEMROOT", ""),
                                            os.path.join(os.environ.get("SYSTEMROOT", ""),
                                                         "System32"), "/usr/bin", "/bin")
                                if p),
        "PYTHONNOUSERSITE": "1",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
        "TEMP": str(workdir / "tmp"),
        "TMP": str(workdir / "tmp"),
        "TMPDIR": str(workdir / "tmp"),
        "HOME": str(workdir / "home"),
        "BLENDER_USER_CONFIG": str(workdir / "user" / "config"),
        "BLENDER_USER_SCRIPTS": str(workdir / "user" / "scripts"),
        "BLENDER_USER_DATAFILES": str(workdir / "user" / "datafiles"),
        "BLENDER_USER_EXTENSIONS": str(workdir / "user" / "extensions"),
    }
    for key in ("SYSTEMROOT", "WINDIR", "COMSPEC", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
                "LANG", "LC_ALL"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    return env


def _redact(line: str, workdir: Path) -> str:
    line = line.replace(str(workdir), "<work>")
    home = os.path.expanduser("~")
    if home and home not in ("/", "~"):
        line = line.replace(home, "<home>")
    return line[:500]


def collect_outputs(out_dir: Path, report: dict) -> dict[str, Output]:
    names: set[str] = set()
    for asset in (report.get("assets") or {}).values():
        names.update((asset.get("files") or {}).values())
    names.update((report.get("files") or {}).values())
    outputs: dict[str, Output] = {}
    root = out_dir.resolve()
    for name in sorted(names):
        if not isinstance(name, str) or not NAME_RE.match(name):
            raise BlenderError(f"nom de sortie refusé: {name!r}")
        path = (out_dir / name).resolve()
        if path.parent != root or not path.is_file():
            raise BlenderError(f"sortie absente ou hors du dossier: {name}")
        media_type = MEDIA_TYPES.get(path.suffix.lower())
        if media_type is None:
            raise BlenderError(f"extension non autorisée: {name}")
        size = path.stat().st_size
        if size <= 0 or size > MAX_OUTPUT_BYTES:
            raise BlenderError(f"taille refusée pour {name}: {size} octets")
        if media_type == "model/gltf-binary":
            try:
                parse_glb(path.read_bytes())
            except (ValueError, KeyError, json.JSONDecodeError) as exc:
                raise BlenderError(f"GLB invalide {name}: {exc}") from exc
        outputs[name] = Output(name, path, media_type, size)
    return outputs


async def run(script: str, params: dict, workdir: Path, *, timeout_s: float = 900,
              on_progress: ProgressCallback | None = None,
              path: str | None = None) -> BlenderResult:
    """Run one approved script. Raises BlenderError / registry.NotApproved."""
    bundle = registry.check_bundle()
    registry.validate_params(script, params)
    path = path or blender_path()
    version = await blender_version(path)
    if version != registry.BLENDER_VERSION:
        raise BlenderError(f"Blender {version} ≠ version épinglée {registry.BLENDER_VERSION}")
    workdir = Path(workdir)
    for sub in ("tmp", "home", "user", "out"):
        (workdir / sub).mkdir(parents=True, exist_ok=True)
    params_path = workdir / "params.json"
    params_path.write_text(json.dumps(params, sort_keys=True), encoding="utf-8")
    out_dir = workdir / "out"
    command = [path, "-b", "--factory-startup", "--disable-autoexec", "-noaudio",
               "--python-exit-code", "3", "--python", str(registry.script_path(script)),
               "--", "--params", str(params_path), "--out", str(out_dir)]
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    loop = asyncio.get_running_loop()
    started = loop.time()
    process = await asyncio.create_subprocess_exec(
        *command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        stdin=asyncio.subprocess.DEVNULL, cwd=str(workdir), env=_environment(workdir), **kwargs)
    tail: deque[str] = deque(maxlen=200)

    async def pump() -> None:
        assert process.stdout is not None
        async for raw in process.stdout:
            line = raw.decode("utf-8", "replace").rstrip()
            match = PROGRESS_RE.match(line)
            if match and on_progress is not None:
                with contextlib.suppress(Exception):
                    await on_progress(float(match.group(1)), match.group(2)[:200])
            if line:
                tail.append(_redact(line, workdir))

    try:
        await asyncio.wait_for(asyncio.gather(pump(), process.wait()), timeout=timeout_s)
    except asyncio.TimeoutError:
        process.kill()
        await process.wait()
        raise BlenderError(f"Blender interrompu après {timeout_s:.0f} s", retryable=True,
                           log_tail="\n".join(tail)) from None
    except asyncio.CancelledError:
        process.kill()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(process.wait(), timeout=10)
        raise
    seconds = round(loop.time() - started, 2)
    log_tail = "\n".join(tail)
    if process.returncode != 0:
        raise BlenderError(f"Blender a échoué (code {process.returncode})", log_tail=log_tail)
    report_path = out_dir / "report.json"
    if not report_path.is_file():
        raise BlenderError("report.json absent", log_tail=log_tail)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("script") != script:
        raise BlenderError("rapport d'un autre script", log_tail=log_tail)
    outputs = collect_outputs(out_dir, report)
    return BlenderResult(report=report, outputs=outputs, log_tail=log_tail, seconds=seconds,
                         versions={"blender": version, "bundle_sha256": bundle,
                                   "generator_version": registry.GENERATOR_VERSION})
