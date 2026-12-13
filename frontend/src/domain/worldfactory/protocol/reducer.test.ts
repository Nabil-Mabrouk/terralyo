import { describe, expect, it } from "vitest";
import { applyEvent, replay, ResyncRequired } from "./reducer";
import type { Snapshot, WorldEvent } from "./types";
import greyboxRun from "./fixtures/greybox-run.json";
import kitSnapshot from "./fixtures/kit-snapshot.json";
import kitStream from "./fixtures/kit-event-stream.json";

// greybox-run.json is recorded from a real server run by the Python suite
// (tests/domain/test_api_flow.py::test_cross_language_fixture), whose
// reducer must reach the same `final` state: one fixture, two languages.
const run = greyboxRun as unknown as { root: Snapshot; events: WorldEvent[]; final: Snapshot };

describe("client reducer", () => {
  it("replays a real server run to the server's final snapshot", () => {
    expect(replay(run.root, run.events)).toEqual(run.final);
  });

  it("replays the kit contract stream", () => {
    const final = replay(kitSnapshot as Snapshot, kitStream as unknown as WorldEvent[]);
    expect(final.stable_revision_id).toBe("r2");
    expect(final.event_watermark).toBe((kitStream as WorldEvent[]).at(-1)!.sequence);
  });

  it("ignores duplicates and never mutates its input", () => {
    const before = structuredClone(run.root);
    const once = applyEvent(run.root, run.events[0]);
    expect(applyEvent(once, run.events[0])).toBe(once);
    expect(run.root).toEqual(before);
  });

  it("requires a resync on gap and stale base", () => {
    expect(() => applyEvent(run.root, run.events[1])).toThrow(ResyncRequired);
    const commit = run.events.find((e) => e.type === "revision.committed")!;
    const stale = { ...commit, sequence: run.root.event_watermark + 1,
      payload: { ...commit.payload, base_revision: "not-the-head" } };
    expect(() => applyEvent(run.root, stale)).toThrow(/stale base/);
  });

  it("replaces the world provenance on provenance.set (M6), like the Python reducer", () => {
    const commit = run.events.find((e) => e.type === "revision.committed")!;
    const provenance = { mode: "real_address", attribution: ["IGN — BD TOPO®, mise à jour : 2026-03-02"] };
    const event = { ...commit, sequence: run.root.event_watermark + 1,
      payload: { ...commit.payload, base_revision: run.root.revision_id,
        operations: [{ op: "provenance.set", provenance }] } } as WorldEvent;
    const after = applyEvent(run.root, event);
    expect(after.provenance).toEqual(provenance);
    expect(after.entities).toEqual(run.root.entities);
    provenance.attribution.push("mutated");
    expect((after.provenance as { attribution: string[] }).attribution).toHaveLength(1);
  });

  it("keeps the identities of untouched entities on a local change", () => {
    const commits = run.events.filter((e) => e.type === "revision.committed");
    const lastSeq = commits.at(-1)!.sequence;
    const before = replay(run.root, run.events.filter((e) => e.sequence < lastSeq));
    const after = applyEvent(before, commits.at(-1)!);
    const changed = after.entities.filter(
      (e) => JSON.stringify(e) !== JSON.stringify(before.entities.find((b) => b.entity_id === e.entity_id)),
    );
    expect(changed.map((e) => e.entity_id)).toEqual(["building-003"]);
  });
});
