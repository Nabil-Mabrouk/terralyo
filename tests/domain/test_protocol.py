"""Wire contracts, reference reducer, GLB writer and greybox generator."""

import json
from pathlib import Path

import pytest

from app.domain.worldfactory import protocol
from app.domain.worldfactory.generators import greybox
from app.domain.worldfactory.generators.glb import parse_glb

KIT = Path(__file__).resolve().parents[2] / "docs" / "world-factory"


def test_schema_copies_match_the_kit():
    for path in protocol.SCHEMA_DIR.glob("*.schema.json"):
        kit = KIT / "contracts" / "web" / path.name
        assert json.loads(path.read_text("utf-8")) == json.loads(kit.read_text("utf-8")), path.name


@pytest.mark.parametrize("name,schema", [
    ("create-world", "create-world"), ("edit-request", "edit-request"),
    ("event", "event"), ("snapshot", "snapshot"),
])
def test_kit_examples_validate(name, schema):
    value = json.loads((KIT / "examples" / "web" / f"{name}.example.json").read_text("utf-8"))
    protocol.validate(schema, value)


def test_kit_event_stream_replays():
    snapshot = json.loads((KIT / "examples/web/snapshot.example.json").read_text("utf-8"))
    events = json.loads((KIT / "examples/web/event-stream.example.json").read_text("utf-8"))
    for event in events:
        protocol.validate("event", event)
    final = protocol.replay(snapshot, events)
    assert final["event_watermark"] == events[-1]["sequence"]
    assert final["stable_revision_id"] == "r2"


def test_reducer_duplicate_gap_stale():
    snapshot = json.loads((KIT / "examples/web/snapshot.example.json").read_text("utf-8"))
    event = json.loads((KIT / "examples/web/event.example.json").read_text("utf-8"))
    with pytest.raises(protocol.ResyncRequired, match="gap"):
        protocol.apply_event(snapshot, event)  # sequence 2 after watermark 0
    first = {**event, "sequence": 1}
    state = protocol.apply_event(snapshot, first)
    assert protocol.apply_event(state, first) is state  # duplicate ignored
    stale = {**event, "sequence": 2}
    with pytest.raises(protocol.ResyncRequired, match="stale base"):
        protocol.apply_event(state, stale)
    assert snapshot["entities"] == []  # input never mutated


def test_invalid_event_rejected():
    event = json.loads((KIT / "examples/web/event.example.json").read_text("utf-8"))
    event["payload"]["operations"][0]["asset"]["sha256"] = "not-a-hash"
    with pytest.raises(protocol.ProtocolError):
        protocol.validate("event", event)


def test_greybox_is_deterministic_and_valid():
    for name, stage_fn in greybox.STAGES.items():
        a, b = stage_fn(42), stage_fn(42)
        assert [s.data for s in a.assets] == [s.data for s in b.assets], name
        assert a.operations == b.operations
        for spec in a.assets:
            document = parse_glb(spec.data)
            assert document["asset"]["version"] == "2.0"
        for op in a.operations:
            if op["op"] == "entity.upsert":
                protocol.validate("scene-entity", op["entity"])
    assert greybox.layout(1) != greybox.layout(2)


def test_greybox_layout_stays_inside_world_and_off_the_road():
    half = greybox.WORLD_SIZE_M / 2
    road_edge = greybox.ROAD_WIDTH_M / 2 + greybox.SIDEWALK_WIDTH_M
    for seed in range(50):
        for b in greybox.layout(seed):
            assert abs(b.x) - b.width / 2 >= road_edge
            assert abs(b.x) + b.width / 2 <= half
            assert abs(b.z) + b.depth / 2 <= half


def test_glb_rejects_truncated_file():
    data = greybox.stage_volumes(1).assets[0].data
    assert parse_glb(data)
    with pytest.raises(ValueError):
        parse_glb(b"glTF" + data[4:-1])
