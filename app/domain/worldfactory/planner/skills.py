"""Skill registry (M7, D033): the only steps a plan may contain.

Every task handler is an approved skill with a manifest
(protocol/schemas/skill-manifest.schema.json). A plan naming an unknown skill,
a skill without handler, or a skill disabled by configuration
(`WF_DISABLED_SKILLS`) is refused before anything is queued. Only skills with
`paid_model_allowed` may reach a non-local model through the gateway. A model
never names code to run: it fills a brief; the plan is built from this list.
"""

from functools import lru_cache

from app.domain.worldfactory import protocol
from app.domain.worldfactory.config import get_wf_settings
from app.domain.worldfactory.errors import unprocessable

# handler -> (worker capabilities, timeout s, resumable, paid model allowed, validation)
_TABLE: dict[str, tuple[list[str], int, bool, bool, list[str]]] = {
    "agent.brief": (["cpu"], 180, True, True,
                    ["brief.schema.json", "réparations bornées (2)", "repli local"]),
    "greybox.terrain": (["cpu"], 300, True, False, ["glb", "catalogue cache"]),
    "greybox.volumes": (["cpu"], 300, True, False, ["glb", "catalogue cache"]),
    "greybox.roofs": (["cpu"], 300, True, False, ["glb", "catalogue cache"]),
    "greybox.facade_variant": (["cpu"], 300, True, False, ["glb", "catalogue cache"]),
    "gameplay.setup": (["cpu"], 300, True, False, ["glb", "collisions"]),
    "play.validate": (["cpu"], 300, True, False, ["gate jouable"]),
    "edit.apply": (["cpu"], 300, True, False, ["edit-request.schema.json", "impact"]),
    "geo.fetch": (["cpu"], 240, True, False, ["source autorisée", "cache"]),
    "geo.terrain": (["cpu"], 300, True, False, ["glb"]),
    "geo.roads": (["cpu"], 300, True, False, ["glb"]),
    "geo.buildings": (["cpu"], 300, True, False, ["glb"]),
    "geo.detail": (["cpu"], 300, True, False, ["glb", "provenance"]),
    "geo.vegetation": (["cpu"], 300, True, False, ["glb", "provenance"]),
    "geo.provenance": (["cpu"], 300, True, False, ["provenance.schema.json"]),
    "geo.playable": (["cpu"], 300, True, False, ["gate jouable"]),
    "blender.run": (["blender"], 900, True, False, ["bundle approuvé", "glb"]),
    "catalogue.reuse": (["cpu"], 120, True, False, ["catalogue cache"]),
    "enrich.assemble": (["cpu"], 300, True, False, ["glb"]),
    "qa.capture": (["browser"], 600, True, False, ["captures réelles"]),
    "qa.review": (["cpu"], 300, True, False, ["règles QA"]),
    "qa.perf": (["browser"], 900, True, False, ["mesure réelle"]),
    "diag.cpu": (["cpu"], 600, True, False, ["checkpoint"]),
    "diag.model": (["cpu"], 300, True, True, ["passerelle budget"]),
}


def _disabled() -> set[str]:
    raw = get_wf_settings().disabled_skills or ""
    return {name.strip() for name in raw.split(",") if name.strip()}


@lru_cache
def _manifests_static() -> dict[str, dict]:
    manifests = {}
    for handler, (capabilities, timeout, resumable, paid, validation) in _TABLE.items():
        manifest = {
            "schema_version": 1, "skill": handler, "version": "1.0.0",
            "status": "validated", "handler": handler,
            "worker_capabilities": capabilities,
            "input_schema": "task-inputs", "output_schema": "task-outcome",
            "events": ["task.started", "task.completed"],
            "timeout_seconds": timeout, "max_attempts": 3, "cacheable": True,
            "resumable": resumable, "paid_model_allowed": paid, "validation": validation,
        }
        protocol.validate("skill-manifest", manifest)
        manifests[handler] = manifest
    return manifests


def manifests() -> dict[str, dict]:
    """Manifests as configured now (disabled skills carry status `disabled`)."""
    disabled = _disabled()
    return {name: ({**m, "status": "disabled"} if name in disabled else m)
            for name, m in _manifests_static().items()}


def check_plan(steps: list[dict]) -> None:
    """Refuse a plan that names a skill that is unknown, unimplemented or disabled."""
    from app.domain.worldfactory.handlers import HANDLERS  # late: handlers import runs

    known = manifests()
    for step in steps:
        handler = step["handler"]
        manifest = known.get(handler)
        if manifest is None:
            raise unprocessable("skill_unknown", f"étape non approuvée : {handler}",
                                {"handler": handler})
        if manifest["status"] == "disabled":
            raise unprocessable("skill_disabled", f"compétence désactivée : {handler}",
                                {"handler": handler})
        remote = set(manifest["worker_capabilities"]) & {"blender", "browser"}
        if not remote and handler not in HANDLERS:
            raise unprocessable("skill_unimplemented", f"aucun handler pour {handler}",
                                {"handler": handler})


def paid_model_allowed(handler: str) -> bool:
    manifest = manifests().get(handler)
    return bool(manifest and manifest["status"] != "disabled" and manifest["paid_model_allowed"])
