"""Wire protocol: JSON Schema validation, canonical hashing, reference reducer.

Schemas are copied from docs/world-factory/contracts/web (the kit stays the
reference). tests/domain/test_protocol.py checks the copies stay identical.
"""

import hashlib
import json
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

SCHEMA_DIR = Path(__file__).parent / "schemas"
SCHEMA_BASE = "https://worldfactory.invalid/schemas/"


class ProtocolError(ValueError):
    """A message does not match its wire schema."""


class ResyncRequired(ValueError):
    """The client/server state cannot apply this event: reload a snapshot."""


@lru_cache
def _registry() -> Registry:
    resources = []
    for path in SCHEMA_DIR.glob("*.schema.json"):
        doc = json.loads(path.read_text(encoding="utf-8"))
        resource = Resource.from_contents(doc)
        resources.append((doc["$id"], resource))
        resources.append((SCHEMA_BASE + path.name, resource))
    return Registry().with_resources(resources)


@lru_cache
def _validator(name: str) -> Draft202012Validator:
    doc = json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator(doc, registry=_registry())


def validate(name: str, value: Any) -> None:
    errors = sorted(_validator(name).iter_errors(value), key=lambda e: list(e.path))
    if errors:
        first = errors[0]
        where = "/".join(str(p) for p in first.absolute_path) or "<root>"
        raise ProtocolError(f"{name}: {where}: {first.message}")


def canonical_hash(value: Any) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ResyncRequired(message)


def check_scene(state: dict) -> None:
    entities = state["entities"]
    by_id = {e["entity_id"]: e for e in entities}
    _require(len(by_id) == len(entities), "duplicate entity")
    for eid, entity in by_id.items():
        _require(entity["asset_ref"] in state["assets"], f"unbound asset {entity['asset_ref']}")
        parent = entity["parent_id"]
        visited = {eid}
        while parent is not None:
            _require(parent not in visited and parent in by_id, "parent cycle or missing parent")
            visited.add(parent)
            parent = by_id[parent]["parent_id"]


def apply_operations(state: dict, operations: list[dict]) -> dict:
    """Apply a revision's operations to a copy of the scene; validate the graph."""
    result = deepcopy(state)
    by_id = {e["entity_id"]: e for e in result["entities"]}
    for op in operations:
        kind = op["op"]
        if kind == "entity.upsert":
            by_id[op["entity"]["entity_id"]] = deepcopy(op["entity"])
        elif kind == "entity.remove":
            _require(op["entity_id"] in by_id, "unknown entity")
            del by_id[op["entity_id"]]
        elif kind == "asset.bind":
            key, value = op["asset_ref"], op["asset"]
            _require(
                key not in result["assets"] or result["assets"][key] == value,
                "immutable asset ref rebound",
            )
            result["assets"][key] = deepcopy(value)
        elif kind == "environment.set":
            result["environment"] = deepcopy(op["environment"])
        elif kind == "provenance.set":
            # World-level provenance (sources, attribution, AOI): replaced as a whole.
            result["provenance"] = deepcopy(op["provenance"])
        else:
            raise ResyncRequired(f"unknown operation {kind}")
    result["entities"] = sorted(by_id.values(), key=lambda e: e["entity_id"])
    check_scene(result)
    return result


def apply_event(state: dict, event: dict) -> dict:
    """Reference reducer (same semantics as the TypeScript client reducer)."""
    _require(event["schema_version"] == state["schema_version"] == 1, "unsupported schema")
    _require(
        (event["world_id"], event["branch_id"]) == (state["world_id"], state["branch_id"]),
        "wrong stream",
    )
    n = event["sequence"]
    if n <= state["event_watermark"]:
        return state
    _require(n == state["event_watermark"] + 1, "gap")
    payload = event["payload"]
    kind = event["type"]
    if kind == "revision.committed":
        _require(payload["base_revision"] == state["revision_id"], "stale base")
        _require(payload["revision_id"] != state["revision_id"], "revision must advance")
        _require(
            payload["stable_revision_id"] == state["stable_revision_id"],
            "stable pointer changes only via stable event",
        )
        result = apply_operations(state, payload["operations"])
        result["revision_id"] = payload["revision_id"]
        result["playable"] = payload["playable"]
    elif kind == "revision.stable":
        _require(
            payload["revision_id"] == state["revision_id"] and state["playable"],
            "stable must be validated playable work head",
        )
        result = deepcopy(state)
        result["stable_revision_id"] = payload["revision_id"]
    else:
        result = deepcopy(state)
    result["event_watermark"] = n
    return result


def replay(snapshot: dict, events: list[dict]) -> dict:
    check_scene(snapshot)
    for event in events:
        snapshot = apply_event(snapshot, event)
    return snapshot
