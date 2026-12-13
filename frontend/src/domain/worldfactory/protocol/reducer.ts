// Deterministic client reducer — same semantics as the Python reference
// (app/domain/worldfactory/protocol/__init__.py). Pure: inputs never mutated.
// Duplicate (seq <= cursor) returns the same object; gap / stale base /
// unknown operation throw ResyncRequired so the caller reloads a snapshot.

import type { Operation, RevisionCommittedPayload, SceneEntity, Snapshot, WorldEvent } from "./types";

export class ResyncRequired extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ResyncRequired";
  }
}

function require(condition: boolean, message: string): asserts condition {
  if (!condition) throw new ResyncRequired(message);
}

const clone = <T>(value: T): T => structuredClone(value);

function sameJson(a: unknown, b: unknown): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

export function checkScene(state: Snapshot): void {
  const byId = new Map(state.entities.map((e) => [e.entity_id, e]));
  require(byId.size === state.entities.length, "duplicate entity");
  for (const [id, entity] of byId) {
    require(entity.asset_ref in state.assets, `unbound asset ${entity.asset_ref}`);
    const visited = new Set([id]);
    let parent = entity.parent_id;
    while (parent !== null) {
      require(!visited.has(parent) && byId.has(parent), "parent cycle or missing parent");
      visited.add(parent);
      parent = byId.get(parent)!.parent_id;
    }
  }
}

export function applyOperations(state: Snapshot, operations: Operation[]): Snapshot {
  const result = clone(state);
  const byId = new Map<string, SceneEntity>(result.entities.map((e) => [e.entity_id, e]));
  for (const op of operations) {
    switch (op.op) {
      case "entity.upsert":
        byId.set(op.entity.entity_id, clone(op.entity));
        break;
      case "entity.remove":
        require(byId.has(op.entity_id), "unknown entity");
        byId.delete(op.entity_id);
        break;
      case "asset.bind": {
        const existing = result.assets[op.asset_ref];
        require(existing === undefined || sameJson(existing, op.asset), "immutable asset ref rebound");
        result.assets[op.asset_ref] = clone(op.asset);
        break;
      }
      case "environment.set":
        result.environment = clone(op.environment);
        break;
      case "provenance.set":
        // World-level provenance (sources, attribution, AOI): replaced as a whole.
        result.provenance = clone(op.provenance);
        break;
      default:
        throw new ResyncRequired(`unknown operation ${(op as { op: string }).op}`);
    }
  }
  result.entities = [...byId.values()].sort((a, b) =>
    a.entity_id < b.entity_id ? -1 : a.entity_id > b.entity_id ? 1 : 0,
  );
  checkScene(result);
  return result;
}

export function applyEvent(state: Snapshot, event: WorldEvent): Snapshot {
  require(event.schema_version === 1 && state.schema_version === 1, "unsupported schema");
  require(event.world_id === state.world_id && event.branch_id === state.branch_id, "wrong stream");
  const n = event.sequence;
  if (n <= state.event_watermark) return state;
  require(n === state.event_watermark + 1, "gap");
  let result: Snapshot;
  if (event.type === "revision.committed") {
    const payload = event.payload as unknown as RevisionCommittedPayload;
    require(payload.base_revision === state.revision_id, "stale base");
    require(payload.revision_id !== state.revision_id, "revision must advance");
    require(
      payload.stable_revision_id === state.stable_revision_id,
      "stable pointer changes only via stable event",
    );
    result = applyOperations(state, payload.operations);
    result.revision_id = payload.revision_id;
    result.playable = payload.playable;
  } else if (event.type === "revision.stable") {
    const revisionId = (event.payload as { revision_id: string }).revision_id;
    require(revisionId === state.revision_id && state.playable, "stable must be validated playable work head");
    result = { ...state, stable_revision_id: revisionId };
  } else {
    // Non-scene events (task/run/budget/quality) only advance the cursor;
    // states are immutable, so sharing the nested scene is safe.
    result = { ...state };
  }
  result.event_watermark = n;
  return result;
}

export function replay(snapshot: Snapshot, events: WorldEvent[]): Snapshot {
  checkScene(snapshot);
  return events.reduce(applyEvent, snapshot);
}
