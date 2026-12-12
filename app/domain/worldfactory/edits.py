"""Local edits: selection + short prompt -> typed patch on ONE entity (instance scope).

LOCAL_ONLY has no model: the prompt is interpreted by explicit French rules
over a closed vocabulary (material colour/weathering, height in storeys,
ambience sound and its volume). Anything else is refused with 422 and the
list of supported requests — never guessed. The agent (M7) will replace the
interpreter, not the patch/impact/commit path below.

Flow: POST validates base/selection/intent synchronously (409 stale_base,
409 branch_busy, 422) and queues an `edit` run; the worker builds the entity,
the impact report (impact.py) and commits against the REQUESTED base revision
— a concurrent change makes the commit fail with stale_base, no silent rebase.
"""

import copy
import re
import time
import unicodedata
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.worldfactory import catalogue, impact, journal, protocol
from app.domain.worldfactory.errors import WFError, conflict, unprocessable
from app.domain.worldfactory.generators import audio, gameplay
from app.domain.worldfactory.generators.glb import glb_bounds
from app.domain.worldfactory.models import Blob, Revision
from app.domain.worldfactory.runs import TaskContext, TaskOutcome, add_run
from app.domain.worldfactory.tenancy import WFContext
from app.domain.worldfactory.worlds import get_branch

STOREY_M = 3.0
MIN_HEIGHT_M = 3.0
MAX_HEIGHT_M = 40.0
DEFAULT_COLOR = [0.70, 0.70, 0.68, 1.0]

COLORS: dict[str, tuple[str, list[float]]] = {
    "ocre": ("ocre", [0.78, 0.53, 0.26, 1.0]),
    "bleu": ("bleu", [0.36, 0.52, 0.72, 1.0]),
    "blanc": ("blanc", [0.92, 0.91, 0.88, 1.0]),
    "blanche": ("blanc", [0.92, 0.91, 0.88, 1.0]),
    "rose": ("rose", [0.86, 0.60, 0.60, 1.0]),
    "jaune": ("jaune", [0.90, 0.78, 0.42, 1.0]),
    "vert": ("vert", [0.45, 0.60, 0.45, 1.0]),
    "rouge": ("rouge", [0.70, 0.30, 0.25, 1.0]),
    "terre cuite": ("terre cuite", [0.66, 0.36, 0.25, 1.0]),
    "terracotta": ("terre cuite", [0.66, 0.36, 0.25, 1.0]),
    "gris": ("gris", [0.55, 0.55, 0.55, 1.0]),
}
SOUNDS = {
    "fountain": ("fontaine", "eau"),
    "bell": ("cloche", "carillon"),
    "waves": ("vague", "mer", "ressac", "plage"),
}
NUMBERS = {"un": 1, "une": 1, "deux": 2, "trois": 3, "1": 1, "2": 2, "3": 3}
SUPPORTED = [
    "Couleur d'enduit ou de toiture : « enduit bleu », « toiture grise »",
    "Vieillissement : « rends la façade plus ancienne »",
    "Hauteur d'un bâtiment : « ajoute un étage », « deux étages de moins »",
    "Ambiance sonore : « ajoute un son de fontaine » (fontaine, cloche, vagues)",
    "Volume : « plus fort », « moins fort », « coupe le son »",
]


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text.replace("’", "'")).strip()


def parse_intent(prompt: str, entity: dict) -> dict:
    """Closed-vocabulary interpretation; raises 422 when nothing is understood."""
    text = _normalize(prompt)
    components = entity.get("components") or {}
    intent: dict[str, Any] = {"fields": [], "summary": []}

    for word, (label, rgba) in COLORS.items():
        if re.search(rf"\b{word}s?e?s?\b", text):
            intent["material"] = {"base_color": rgba, "label": label}
            intent["summary"].append(f"teinte {label}")
            break
    if re.search(r"\b(ancien|ancienne|vieilli|vieillie|vieux|vieille|patine|use|usee)\b", text):
        intent.setdefault("material", {})["weathered"] = True
        intent["summary"].append("aspect vieilli")
    if "material" in intent:
        intent["fields"].append("material")

    storey = re.search(r"\b(un|une|deux|trois|[123])? ?etages?\b", text)
    count = NUMBERS.get(storey.group(1), 1) if storey and storey.group(1) else 1
    if re.search(r"\b(plus haut|sureleve|surelever|rehausse|ajoute|de plus)\b", text) and (
            storey or "plus haut" in text or "sureleve" in text or "rehausse" in text):
        intent["height_delta_m"] = STOREY_M * count
    elif re.search(r"\b(plus bas|moins haut|enleve|retire|de moins|abaisse)\b", text) and (
            storey or "plus bas" in text or "moins haut" in text or "abaisse" in text):
        intent["height_delta_m"] = -STOREY_M * count
    if "height_delta_m" in intent:
        if "dimensions_m" not in components:
            raise unprocessable("intent_not_applicable",
                                "la hauteur ne se modifie que sur un bâtiment",
                                {"supported": SUPPORTED})
        n = abs(int(intent["height_delta_m"] // STOREY_M))
        sign = "+" if intent["height_delta_m"] > 0 else "−"
        intent["summary"].append(f"{sign}{n} étage{'s' if n > 1 else ''}")
        intent["fields"].append("geometry")

    if re.search(r"\b(coupe|supprime|enleve|retire|arrete)\b.*\b(son|bruit|ambiance)\b"
                 r"|\bsilence\b", text):
        if not components.get("audio"):
            raise unprocessable("intent_not_applicable", "cet objet n'a pas de son",
                                {"supported": SUPPORTED})
        intent["audio"] = {"remove": True}
        intent["summary"].append("son retiré")
    else:
        kind = next((k for k, words in SOUNDS.items()
                     if any(re.search(rf"\b{w}s?\b", text) for w in words)), None)
        if kind is not None:
            intent["audio"] = {"kind": kind}
            intent["summary"].append(f"son de {audio.KINDS[kind].lower()}")
        elif re.search(r"\b(plus fort|moins fort|plus doux|baisse le son|monte le son)\b", text):
            if not components.get("audio"):
                raise unprocessable("intent_not_applicable", "cet objet n'a pas de son",
                                    {"supported": SUPPORTED})
            louder = re.search(r"\b(plus fort|monte)\b", text) is not None
            intent["audio"] = {"gain_factor": 1.5 if louder else 1 / 1.5}
            intent["summary"].append("volume augmenté" if louder else "volume baissé")
        elif re.search(r"\b(son|bruit|ambiance)\b", text):
            raise unprocessable("intent_ambiguous", "quel son ? fontaine, cloche ou vagues",
                                {"supported": SUPPORTED})
    if "audio" in intent:
        intent["fields"].append("audio")

    if not intent["fields"]:
        raise unprocessable("intent_not_understood",
                            "demande non comprise par l'interpréteur local (sans IA)",
                            {"supported": SUPPORTED})
    intent["summary"] = ", ".join(intent["summary"])
    return intent


# ------------------------------------------------------------------- request

async def create_edit(db: AsyncSession, ctx: WFContext, world_id: str, branch_id: str,
                      body: dict) -> dict:
    """Validate synchronously and stage the edit run (caller commits)."""
    try:
        protocol.validate("edit-request", body)
    except protocol.ProtocolError as exc:
        raise unprocessable("validation_error", str(exc)) from exc
    if body["scope"] != "instance":
        raise unprocessable("scope_not_available",
                            "seule la portée « instance » est ouverte ; project/library/"
                            "studio_migration demandent une politique explicite")
    if body["budget"]["mode"] != "LOCAL_ONLY":
        raise unprocessable("budget_mode_unavailable",
                            "no external model is configured: LOCAL_ONLY only")
    await get_branch(db, ctx, world_id, branch_id)  # tenant check -> 404
    branch = await journal.lock_branch(db, branch_id, ctx.tenant_id)
    if branch.work_head != body["base_revision"]:
        raise conflict("stale_base", "base revision is not the current work head",
                       {"base_revision": body["base_revision"], "work_head": branch.work_head})
    if branch.active_mutation_run is not None:
        raise conflict("branch_busy", "a run is already modifying this branch",
                       {"run_id": branch.active_mutation_run})
    base = await journal.load_revision(db, ctx.tenant_id, body["base_revision"])
    entity = next((e for e in base.manifest["entities"]
                   if e["entity_id"] == body["entity_id"]), None)
    if entity is None:
        raise WFError(404, "entity_not_found", "entity not in base revision",
                      {"entity_id": body["entity_id"]})
    intent = parse_intent(body["prompt"], entity)
    label = (entity.get("components") or {}).get("label") or entity["entity_id"]
    edit = {"base_revision": base.id, "entity_id": entity["entity_id"],
            "component": body.get("component"), "prompt": body["prompt"].strip(),
            "intent": intent}
    plan = [("edit.apply", f"Retouche de {label} : {intent['summary']}", 1)]
    if base.playable:
        # A playable world keeps its stable head in step only through the gate.
        plan.append(gameplay.VALIDATE_STEP)
    run, _ = await add_run(db, branch, kind="edit", plan=plan,
                           budget=body["budget"], inputs={"edit": edit})
    await db.flush()
    return {"run_id": run.id, "world_id": world_id, "branch_id": branch_id,
            "base_revision": base.id, "entity_id": entity["entity_id"],
            "intent": {"summary": intent["summary"], "fields": intent["fields"]},
            "urls": {"run": f"/api/wf/v1/runs/{run.id}"}}


# ------------------------------------------------------------------- worker

async def asset_bounds(db: AsyncSession, tenant_id: str, scene: dict) -> dict:
    """Local AABB per mesh asset: catalogue manifest, else measured from the blob."""
    bounds = {}
    for ref, asset in scene["assets"].items():
        if asset["media_type"] != "model/gltf-binary":
            continue
        version = await catalogue.resolve(db, tenant_id, ref) if catalogue.REF_RE.match(ref) \
            else None
        if version is not None and "bounds_m" in version.manifest:
            bounds[ref] = version.manifest["bounds_m"]
            continue
        blob = await db.get(Blob, asset["sha256"])
        if blob is not None and blob.storage == "db" and blob.data:
            bounds[ref] = glb_bounds(blob.data)
    return bounds


def _base_color(version_manifest: dict | None) -> list[float]:
    params = ((version_manifest or {}).get("generator") or {}).get("params") or {}
    color = params.get("base_color")
    return list(color) if isinstance(color, list) and len(color) == 4 else list(DEFAULT_COLOR)


async def ensure_ambience(db: AsyncSession, tenant_id: str, kind: str):
    """Catalogue ambience loop for `kind` (fixed seed: one reusable asset per sound)."""
    ref = f"ambience-{kind}@{audio.GENERATOR_VERSION}"
    resolved = await catalogue.ensure_generated(
        db, tenant_id, asset_ref=ref, build=lambda: audio.synthesise(kind, 1),
        validate=audio.validate_wav, media_type="audio/wav",
        category="audio/ambience", tags=["ambience", kind],
        cache_inputs={"generator": audio.GENERATOR_ID,
                      "generator_version": audio.GENERATOR_VERSION,
                      "asset_ref": ref, "params": {"kind": kind, "seed": 1,
                                                   "seconds": audio.SECONDS}})
    return ref, resolved


async def edit_apply(factory: async_sessionmaker[AsyncSession], ctx: TaskContext) -> TaskOutcome:
    started = time.perf_counter()
    edit = ctx.inputs["edit"]
    intent = edit["intent"]
    binds: list[dict] = []
    reuse = {"reused": [], "created": []}
    async with factory() as db:
        base: Revision = await journal.load_revision(db, ctx.tenant_id, edit["base_revision"])
        before = journal.scene_from_manifest(
            base.manifest, world_id=ctx.world_id, branch_id=ctx.branch_id, revision_id=base.id,
            stable_revision_id=None, watermark=0)
        entities = {e["entity_id"]: e for e in before["entities"]}
        target = copy.deepcopy(entities[edit["entity_id"]])
        upserts = [target]

        if "material" in intent:
            current = (target.get("overrides") or {}).get("material") or {}
            version = await catalogue.resolve(db, ctx.tenant_id, target["asset_ref"]) \
                if catalogue.REF_RE.match(target["asset_ref"]) else None
            color = intent["material"].get("base_color") or current.get("base_color") \
                or _base_color(version.manifest if version else None)
            roughness = current.get("roughness", 0.9)
            if intent["material"].get("weathered"):
                color = [round(c * 0.78, 4) for c in color[:3]] + [1.0]
                roughness = 0.98
            target.setdefault("overrides", {})["material"] = {
                "base_color": [round(c, 4) for c in color], "roughness": roughness}

        if "height_delta_m" in intent:
            dims = target["components"]["dimensions_m"]
            new_h = round(min(MAX_HEIGHT_M, max(MIN_HEIGHT_M, dims[1] + intent["height_delta_m"])),
                          2)
            target["components"]["dimensions_m"] = [dims[0], new_h, dims[2]]
            target["transform"]["scale"][1] = new_h
            # Children are in the parent's unit space: keep their real size.
            for child in impact.descendants(entities, target["entity_id"]):
                child_entity = copy.deepcopy(entities[child])
                roof = (child_entity.get("components") or {}).get("roof")
                if child_entity["parent_id"] == target["entity_id"] and roof:
                    child_entity["transform"]["scale"][1] = round(roof["height_m"] / new_h, 4)
                    upserts.append(child_entity)

        if "audio" in intent:
            spec = intent["audio"]
            components = target.setdefault("components", {})
            if spec.get("remove"):
                components.pop("audio", None)
            elif "gain_factor" in spec:
                sound = dict(components["audio"])
                sound["gain"] = round(min(2.0, max(0.05, sound["gain"] * spec["gain_factor"])), 3)
                components["audio"] = sound
            else:
                kind = spec["kind"]
                ref, resolved = await ensure_ambience(db, ctx.tenant_id, kind)
                reuse["reused" if resolved.reused else "created"].append(ref)
                if ref not in before["assets"]:
                    binds.append({"op": "asset.bind", "asset_ref": ref,
                                  "asset": catalogue.descriptor(resolved.version)})
                components["audio"] = {"asset_ref": ref, "kind": kind,
                                       "label": audio.KINDS[kind], "gain": 0.8, "loop": True,
                                       "radius_m": 25.0}

        operations = binds + [{"op": "entity.upsert", "entity": e} for e in upserts]
        after = protocol.apply_operations(before, operations)
        bounds = await asset_bounds(db, ctx.tenant_id, after)
    report = impact.analyse(before, after, edit["entity_id"], intent["fields"], bounds)
    label = (target.get("components") or {}).get("label") or target["entity_id"]
    return TaskOutcome(
        operations=operations,
        reason=f"Retouche de {label} : {intent['summary']}",
        playable=base.playable,
        base_revision=edit["base_revision"],
        impact=report,
        result={"prompt": edit["prompt"], "intent": intent, "impact": report,
                "catalogue": reuse, "blender_invocations": 0,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                "external_cost": "0"},
    )
