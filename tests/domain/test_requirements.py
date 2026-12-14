"""Every third-party package imported by app/domain must be installed by the
image: the core imports app.domain.routers inside `except ImportError`, so a
missing package silently drops every domain route in production."""

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Import name -> distribution that provides it (when they differ or come
# transitively from a pinned chassis package).
PROVIDED_BY = {"pydantic_settings": "pydantic-settings", "starlette": "fastapi", "PIL": "pillow"}
# Not part of the server image: Blender scripts run in Blender's embedded
# Python; the remote agent runs on the creator's PC (agent_requirements.txt).
BLENDER_SCRIPTS = ROOT / "app" / "domain" / "worldfactory" / "blender" / "scripts"
AGENT = ROOT / "app" / "domain" / "worldfactory" / "agent.py"


def _pinned(files=("requirements.txt", "requirements.domain.txt")) -> set[str]:
    names = set()
    for req in files:
        for line in (ROOT / req).read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                names.add(re.split(r"[\[=<>~! ]", line, maxsplit=1)[0].lower().replace("_", "-"))
    return names


def _imports(paths=None) -> set[str]:
    found = set()
    if paths is None:
        paths = [p for p in (ROOT / "app" / "domain").rglob("*.py")
                 if BLENDER_SCRIPTS not in p.parents and p != AGENT]
    for path in paths:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.add(node.module.split(".")[0])
    return found


def test_domain_imports_are_in_requirements():
    pinned = _pinned()
    missing = []
    for name in sorted(_imports()):
        if name == "app" or name in sys.stdlib_module_names:
            continue
        dist = PROVIDED_BY.get(name, name).lower().replace("_", "-")
        if dist not in pinned:
            missing.append(name)
    assert missing == [], f"add to requirements.domain.txt: {missing}"


def _module_files(dotted: str) -> list[Path]:
    """Files Python runs to import `app.x.y`: each package __init__ on the way, then the module."""
    parts = dotted.split(".")
    files = []
    for i in range(1, len(parts) + 1):
        base = ROOT.joinpath(*parts[:i])
        for candidate in (base / "__init__.py", base.with_suffix(".py")):
            if candidate.is_file():
                files.append(candidate)
                break
    return files


def _app_closure(start: Path) -> list[Path]:
    """`start` plus every app.* module it imports, transitively (lazy imports included)."""
    seen, todo = set(), [start]
    while todo:
        path = todo.pop()
        if path in seen:
            continue
        seen.add(path)
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            modules = []
            if isinstance(node, ast.Import):
                modules = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                # `from pkg import name` may name a submodule as well as an attribute.
                modules = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
            for module in modules:
                if module.split(".")[0] == "app":
                    todo.extend(_module_files(module))
    return sorted(seen)


def test_agent_imports_are_in_agent_requirements():
    # Follow the app.* modules the agent imports (registry, runner, glb...):
    # a third-party import there must be installed on the creator's PC too.
    pinned = _pinned(("app/domain/worldfactory/agent_requirements.txt",))
    missing = [name for name in sorted(_imports(_app_closure(AGENT)))
               if name != "app" and name not in sys.stdlib_module_names
               and name.lower() not in pinned]
    assert missing == [], f"add to agent_requirements.txt: {missing}"


def test_server_never_imports_the_agent_or_blender_scripts():
    for path in (ROOT / "app" / "domain").rglob("*.py"):
        if path == AGENT or BLENDER_SCRIPTS in path.parents:
            continue
        text = path.read_text(encoding="utf-8")
        assert "worldfactory.agent" not in text and "import bpy" not in text, path
