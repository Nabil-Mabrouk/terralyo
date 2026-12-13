// Wire types for the World Factory V2 protocol.
// Source of truth: app/domain/worldfactory/protocol/schemas/*.schema.json
// (copies of docs/world-factory/contracts/web). Kept by hand and checked by
// reducer.test.ts against fixtures produced by the Python reference reducer.

export type Vec3 = [number, number, number];

export interface Transform {
  position_m: Vec3;
  rotation_deg: Vec3;
  scale: Vec3;
}

export interface SceneEntity {
  entity_id: string;
  parent_id: string | null;
  asset_ref: string;
  transform: Transform;
  overrides: Record<string, unknown>;
  components: Record<string, unknown>;
  initial_state: Record<string, unknown>;
  chunk_id: string;
  [extra: string]: unknown;
}

export interface AssetDescriptor {
  sha256: string;
  size_bytes: number;
  media_type: string;
}

export interface Snapshot {
  schema_version: 1;
  world_id: string;
  branch_id: string;
  revision_id: string;
  stable_revision_id: string | null;
  event_watermark: number;
  entities: SceneEntity[];
  assets: Record<string, AssetDescriptor>;
  environment: Record<string, unknown>;
  playable: boolean;
  provenance: Record<string, unknown>;
}

export type Operation =
  | { op: "entity.upsert"; entity: SceneEntity }
  | { op: "entity.remove"; entity_id: string }
  | { op: "asset.bind"; asset_ref: string; asset: AssetDescriptor }
  | { op: "environment.set"; environment: Record<string, unknown> }
  | { op: "provenance.set"; provenance: Record<string, unknown> };

export type EventType =
  | "run.started" | "run.plan_ready" | "run.plan_revised" | "run.heartbeat" | "run.summary"
  | "run.completed" | "run.paused" | "run.cancelled" | "run.blocked"
  | "task.started" | "task.progress" | "task.validating" | "task.completed" | "task.failed"
  | "task.blocked" | "task.cancelled"
  | "asset.reused" | "asset.created"
  | "budget.updated" | "budget.warning" | "budget.blocked"
  | "preview.available" | "quality.issue.detected" | "quality.issue.resolved"
  | "checkpoint.saved" | "revision.committed" | "revision.stable";

export interface RevisionCommittedPayload {
  base_revision: string;
  revision_id: string;
  stable_revision_id: string | null;
  operations: Operation[];
  reason: string;
  playable: boolean;
  impact?: EditImpact;
}

/** Impact report of a commit: generator stages fill entities/aabb/chunks;
 * local edits add the typed/spatial analysis and derived hashes. */
export interface EditImpact {
  entities?: string[];
  aabb?: { min: Vec3; max: Vec3 } | null;
  chunks?: string[];
  fields?: string[];
  rebuild?: string[];
  changed?: string[];
  unchanged?: string[];
  spatial?: { children: string[]; shadow_neighbours: string[] };
  other_entities_unchanged?: boolean;
  rollback_to?: string;
  rollback_ordinal?: number;
}

export interface WorldEvent {
  schema_version: 1;
  event_id: string;
  world_id: string;
  branch_id: string;
  sequence: number;
  occurred_at: string;
  type: EventType;
  run_id: string | null;
  task_id: string | null;
  payload: Record<string, unknown>;
}

export interface ControlMessage {
  type: "resync_required" | "unauthorized";
  reason?: string;
  watermark?: number;
}
