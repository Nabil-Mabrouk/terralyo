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
PROVIDED_BY = {"pydantic_settings": "pydantic-settings", "starlette": "fastapi"}


def _pinned() -> set[str]:
    names = set()
    for req in ("requirements.txt", "requirements.domain.txt"):
        for line in (ROOT / req).read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                names.add(re.split(r"[\[=<>~! ]", line, maxsplit=1)[0].lower().replace("_", "-"))
    return names


def _imports() -> set[str]:
    found = set()
    for path in (ROOT / "app" / "domain").rglob("*.py"):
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
