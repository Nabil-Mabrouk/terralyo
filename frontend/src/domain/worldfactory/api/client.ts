// World Factory REST client + authenticated SSE reader.
// The API lives on another origin (api.<domain>) and authenticates with the
// chassis Bearer token, which EventSource cannot send: the stream is read
// with fetch + ReadableStream, with manual Last-Event-ID resume.

import { apiFetch } from "../../../api";
import type { ControlMessage, Snapshot, WorldEvent } from "../protocol/types";
import type { PlayState } from "../runtime/playSave";

const API = import.meta.env.VITE_API_URL ?? "";
export const WF = "/api/wf/v1";

export class WFApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details?: unknown) {
    super(message);
    this.name = "WFApiError";
  }
}

async function json<T>(response: Response): Promise<T> {
  if (response.ok) return (await response.json()) as T;
  let code = "http_error";
  let message = `HTTP ${response.status}`;
  let details: unknown;
  try {
    const body = (await response.json()) as { code?: string; message?: string; details?: unknown };
    code = body.code ?? code;
    message = body.message ?? message;
    details = body.details;
  } catch {
    /* non-JSON error body */
  }
  throw new WFApiError(response.status, code, message, details);
}

export interface AIStatus {
  configured: boolean;
  reachable?: boolean;
  message?: string;
  models: { id: string; priced: boolean; unit_prices: Record<string, string> | null }[];
  key: { spend: number | null; max_budget: number | null } | null;
  default_model: string | null;
  run_budget_max: string;
  currency: string;
  local_interpreter: string;
}

export interface Brief {
  summary: string;
  building_count: number;
  floors: { min: number; max: number };
  roof: "gable" | "flat" | "mixed";
  palette: string[];
  time_of_day: string;
  unsupported: string[];
  assumptions: string[];
}

export interface WorldSummary {
  world_id: string;
  name: string;
  input_mode: string;
  prompt: string | null;
  brief: Record<string, unknown>;
  seed: number;
  // Real place (M6): area of interest in Lambert-93, null for fictional worlds.
  aoi?: { crs: string; radius_m: number; size_m: number; origin: Record<string, number | null> } | null;
  created_at: string | null;
  branch: {
    branch_id: string;
    name: string;
    work_head: string | null;
    stable_head: string | null;
    event_watermark: number;
    active_run_id: string | null;
    last_run_id?: string | null;
  } | null;
}

export interface CreatedWorld {
  world_id: string;
  branch_id: string;
  run_id: string;
  urls: { snapshot: string; events: string; run: string };
}

export interface GeoLocation {
  longitude: number;
  latitude: number;
  source_id: string;
}

export interface GeoCandidate {
  label: string;
  score: number;
  type: string;
  precision: string;
  precision_note: string;
  city: string | null;
  postcode: string | null;
  context: string | null;
  location: GeoLocation;
  source_feature_id: string | null;
  covered: boolean;
  /** Squares: centre of the BD TOPO geometry, its size and a radius that holds it. */
  extent_m?: [number, number];
  suggested_radius_m?: number;
  address_location?: GeoLocation;
}

/** Look of a real place: game-like drawing of the measured layout, or the aerial photograph. */
export type PlaceStyle = "stylized" | "photo";

export interface GeocodeResult {
  candidates: GeoCandidate[];
  ambiguous: boolean;
  ambiguity_reasons: string[];
  must_choose: boolean;
  source: { source_id: string; name: string; licensor: string; license_ref: string; license_url: string };
  attribution: string;
}

export interface RevisionSummary {
  revision_id: string;
  parent_id: string | null;
  ordinal: number;
  reason: string;
  status: "preview" | "validated" | "rejected";
  playable: boolean;
  run_id: string | null;
  event_seq: number | null;
  entity_count: number;
  operation_count: number;
  manifest_hash: string;
  content_hash: string;
  is_work_head: boolean;
  is_stable: boolean;
  created_at: string | null;
}

export interface RunTask {
  task_id: string;
  position: number;
  handler: string;
  title: string;
  status: string;
  attempts: number;
  max_attempts: number;
  weight: number;
  error: string | null;
  key: string | null;
  capability: string;
  timeout_seconds: number;
  depends_on: string[];
  progress: { fraction: number | null; message: string } | null;
  has_checkpoint: boolean;
  /** Supervisor view of an in-flight task: lease alive + recent signal. */
  liveness: {
    state: "active" | "silent" | "lost";
    silent_for_s: number;
    elapsed_s: number;
    worker: string | null;
    timeout_s: number;
  } | null;
}

export interface RunState {
  run_id: string;
  status: string;
  kind: string;
  blocked_reason: string | null;
  budget: { mode: string; currency: string; maximum: string };
  progress: {
    accepted_weight: number; total_weight: number; ratio: number;
    tasks_done: number; tasks_total: number;
  };
  error: string | null;
  started_at: string | null;
  finished_at: string | null;
  last_heartbeat_at: string | null;
  last_summary_at: string | null;
  tasks: RunTask[];
}

/** Ledger figures are exact decimal strings (never floats). */
export interface CostLine {
  call_id: string;
  task_id: string | null;
  task_title: string | null;
  purpose: string;
  provider: string;
  model: string;
  local: boolean;
  status: "reserved" | "settled" | "unknown" | "refused" | "released";
  currency: string;
  reserved: string | null;
  computed: string | null;
  billed: string | null;
  reason: string | null;
  error: string | null;
  duration_ms: number | null;
}

export interface RunCosts {
  run_id: string;
  mode: string;
  currency: string;
  maximum: string;
  computed: string;
  reserved: string;
  billed: string;
  unknown: { count: number; reserved: string };
  local_calls: number;
  external_calls: number;
  refused_calls: number;
  scopes: { kind: string; cap: string; available: string; blocked_reason: string | null }[];
  lines: CostLine[];
}

export interface EditAccepted {
  run_id: string;
  base_revision: string;
  entity_id: string;
  intent: { summary: string; fields: string[] };
}

export interface RollbackResult {
  revision_id: string;
  ordinal: number;
  target_revision: string;
  content_hash: string;
  target_content_hash: string;
}

export interface CatalogueItem {
  asset_ref: string;
  asset_id: string;
  version: string;
  category: string;
  tags: string[];
  status: string;
  manifest_sha256: string;
  asset: { sha256: string; size_bytes: number; media_type: string };
  usage?: { worlds: number; instances: number };
}

export interface PlaySaveWire {
  revision_id: string;
  schema_version: number;
  state: PlayState;
  stable_revision_id: string | null;
  updated_at: string | null;
}

export interface QaIssue {
  rule: string;
  severity: "critical" | "major" | "minor" | "info";
  message: string;
  entity_id: string | null;
  position_m?: number[];
  views?: string[];
  detail: Record<string, unknown>;
}

export interface QaView {
  name: string;
  label: string;
  sha256: string;
  stats: Record<string, number>;
}

export interface QaIteration {
  iteration: number;
  final: boolean;
  revision_id: string;
  score: number;
  issues: QaIssue[];
  by_rule: Record<string, number>;
  fixes: { rule: string; entity_id?: string; fix: Record<string, unknown> }[];
  views: QaView[];
  kept: string | null;
  best: { iteration: number; revision_id: string; score: number } | null;
  skipped: string | null;
}

export interface PerfResult {
  target: { fps: number; low_1pct_fps: number };
  passes: { frames: number; avg_fps: number; p95_ms: number; low1_fps: number; p99_ms?: number }[];
  summary: { avg_fps_min: number; low1_fps_min: number; p95_ms_max: number; loaded_mb: number | null };
  met: boolean;
  verdict: string;
  profile: Record<string, unknown>;
}

export interface RunQa {
  run_id: string;
  iterations: QaIteration[];
  perf: PerfResult | null;
  status: Record<string, string>;
}

export interface WorkerInfo {
  worker_id: string;
  kind: "local" | "remote";
  label: string | null;
  capabilities: string[];
  versions: Record<string, unknown>;
  status: string;
  last_seen_s: number;
}

export interface WorkerToken {
  token_id: string;
  label: string;
  capabilities: string[];
  status: "active" | "revoked" | "expired";
  created_at: string | null;
  expires_at: string | null;
  last_used_at: string | null;
  token?: string;
  notice?: string;
}

const LOCAL_BUDGET = { mode: "LOCAL_ONLY", currency: "USD", maximum: "0" };

function postJson(path: string, body: unknown, idempotencyKey: string): Promise<Response> {
  return apiFetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "Idempotency-Key": idempotencyKey },
    body: JSON.stringify(body),
  });
}

export const wfApi = {
  me: async () => json<{ tenant_id: string; role: string; can_write: boolean }>(await apiFetch(`${WF}/me`)),
  listWorlds: async () => json<{ items: WorldSummary[] }>(await apiFetch(`${WF}/worlds`)),
  getWorld: async (worldId: string) => json<WorldSummary>(await apiFetch(`${WF}/worlds/${worldId}`)),
  createWorld: async (prompt: string, idempotencyKey: string, seed?: number) =>
    json<CreatedWorld>(
      await apiFetch(`${WF}/worlds`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Idempotency-Key": idempotencyKey },
        body: JSON.stringify({
          mode: "prompt",
          prompt,
          budget: { mode: "LOCAL_ONLY", currency: "USD", maximum: "0" },
          ...(seed === undefined ? {} : { seed }),
        }),
      }),
    ),
  // M7: the prompt becomes a brief, read locally (free) or by a proxy model under a cap.
  createInterpretedWorld: async (prompt: string, idempotencyKey: string, model: string | null,
    maximumUsd: string) =>
    json<CreatedWorld>(
      await postJson(`${WF}/worlds`, {
        mode: "prompt", prompt, interpret: true,
        ...(model ? { model } : {}),
        budget: model ? { mode: "HYBRID_CAPPED", currency: "USD", maximum: maximumUsd } : LOCAL_BUDGET,
      }, idempotencyKey),
    ),
  aiStatus: async () => json<AIStatus>(await apiFetch(`${WF}/ai/status`)),
  // Address search on submit only (never per keystroke): the provider forbids autocomplete abuse.
  geocode: async (q: string, limit = 5) =>
    json<GeocodeResult>(
      await apiFetch(`${WF}/geocode`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ q, limit }),
      }),
    ),
  createAddressWorld: async (location: GeoLocation, radiusM: number, name: string, idempotencyKey: string,
    style: PlaceStyle = "stylized") =>
    json<CreatedWorld>(
      await postJson(`${WF}/worlds`, { mode: "address", location, radius_m: radiusM, name, style,
        budget: LOCAL_BUDGET }, idempotencyKey),
    ),
  snapshot: async (worldId: string, branchId: string, revisionId?: string) =>
    json<Snapshot>(
      await apiFetch(
        `${WF}/worlds/${worldId}/branches/${branchId}/snapshot` +
          (revisionId ? `?revision=${encodeURIComponent(revisionId)}` : ""),
      ),
    ),
  revisions: async (worldId: string, branchId: string) =>
    json<{ items: RevisionSummary[]; next_before: number | null }>(
      await apiFetch(`${WF}/worlds/${worldId}/branches/${branchId}/revisions?limit=200`),
    ),
  run: async (runId: string) => json<RunState>(await apiFetch(`${WF}/runs/${runId}`)),
  costs: async (runId: string) => json<RunCosts>(await apiFetch(`${WF}/runs/${runId}/costs`)),
  command: async (runId: string, command: "pause" | "resume" | "cancel") =>
    json<RunState>(
      await apiFetch(`${WF}/runs/${runId}/commands`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ command }),
      }),
    ),
  edit: async (worldId: string, branchId: string, baseRevision: string, entityId: string,
    prompt: string, idempotencyKey: string) =>
    json<EditAccepted>(
      await postJson(`${WF}/worlds/${worldId}/branches/${branchId}/edits`, {
        base_revision: baseRevision, entity_id: entityId, prompt, scope: "instance",
        budget: LOCAL_BUDGET,
      }, idempotencyKey),
    ),
  rollback: async (worldId: string, branchId: string, baseRevision: string, targetRevision: string,
    idempotencyKey: string) =>
    json<RollbackResult>(
      await postJson(`${WF}/worlds/${worldId}/branches/${branchId}/rollback`,
        { base_revision: baseRevision, target_revision: targetRevision }, idempotencyKey),
    ),
  fork: async (worldId: string, branchId: string, revisionId: string, name: string,
    idempotencyKey: string) =>
    json<WorldSummary>(
      await postJson(`${WF}/worlds/${worldId}/branches/${branchId}/fork`,
        { revision_id: revisionId, name }, idempotencyKey),
    ),
  assets: async (query?: string) =>
    json<{ items: CatalogueItem[]; next_cursor: string | null }>(
      await apiFetch(`${WF}/assets?limit=200${query ? `&query=${encodeURIComponent(query)}` : ""}`),
    ),
  makePlayable: async (worldId: string, branchId: string, idempotencyKey: string) =>
    json<{ run_id: string }>(
      await postJson(`${WF}/worlds/${worldId}/branches/${branchId}/playable`, {}, idempotencyKey),
    ),
  enrich: async (worldId: string, branchId: string, idempotencyKey: string) =>
    json<{ run_id: string; blender_steps: number; reused_steps: number }>(
      await postJson(`${WF}/worlds/${worldId}/branches/${branchId}/enrich`, {}, idempotencyKey),
    ),
  runQa: async (runId: string) => json<RunQa>(await apiFetch(`${WF}/runs/${runId}/qa`)),
  workers: async () => json<{ items: WorkerInfo[] }>(await apiFetch(`${WF}/workers`)),
  workerTokens: async () => json<{ items: WorkerToken[] }>(await apiFetch(`${WF}/worker-tokens`)),
  createWorkerToken: async (label: string, capabilities: string[]) =>
    json<WorkerToken>(
      await apiFetch(`${WF}/worker-tokens`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ label, capabilities }),
      }),
    ),
  revokeWorkerToken: async (tokenId: string) =>
    json<WorkerToken>(await apiFetch(`${WF}/worker-tokens/${tokenId}`, { method: "DELETE" })),
  /** null when this user has no save on the branch. */
  playSave: async (worldId: string, branchId: string): Promise<PlaySaveWire | null> => {
    const response = await apiFetch(`${WF}/worlds/${worldId}/branches/${branchId}/play-save`);
    if (response.status === 404) return null;
    return json<PlaySaveWire>(response);
  },
  putPlaySave: async (worldId: string, branchId: string, revisionId: string, state: PlayState) =>
    json<PlaySaveWire>(
      await apiFetch(`${WF}/worlds/${worldId}/branches/${branchId}/play-save`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ revision_id: revisionId, schema_version: 1, state }),
      }),
    ),
  blob: async (sha256: string, signal?: AbortSignal): Promise<ArrayBuffer> => {
    const response = await apiFetch(`${WF}/blobs/${sha256}`, { signal });
    if (!response.ok) await json(response);
    return response.arrayBuffer();
  },
};

// ------------------------------------------------------------------ SSE

export interface StreamHandlers {
  onEvent: (event: WorldEvent) => void;
  onControl: (message: ControlMessage) => void;
  onStatus: (status: "connecting" | "open" | "retrying" | "closed", detail?: string) => void;
}

async function refreshToken(): Promise<boolean> {
  const response = await fetch(`${API}/api/auth/refresh`, { method: "POST", credentials: "include" });
  if (!response.ok) return false;
  const data = (await response.json()) as { access_token: string };
  localStorage.setItem("access_token", data.access_token);
  return true;
}

/** Parse one SSE block ("id: …\nevent: …\ndata: …"). Comments are ignored. */
export function parseSseBlock(block: string): { id?: string; event?: string; data?: string } | null {
  const out: { id?: string; event?: string; data?: string } = {};
  for (const line of block.split("\n")) {
    if (!line || line.startsWith(":")) continue;
    const index = line.indexOf(":");
    const field = index === -1 ? line : line.slice(0, index);
    const value = index === -1 ? "" : line.slice(index + 1).replace(/^ /, "");
    if (field === "data") out.data = out.data === undefined ? value : `${out.data}\n${value}`;
    else if (field === "id") out.id = value;
    else if (field === "event") out.event = value;
  }
  return out.data === undefined ? null : out;
}

/**
 * Durable stream reader. `getCursor` is read at every (re)connection so the
 * caller's validated cursor decides where to resume (Last-Event-ID). Stops on
 * abort, on control messages (the caller resyncs and reopens) and on 401/403.
 */
export async function openEventStream(
  url: string,
  getCursor: () => number,
  handlers: StreamHandlers,
  signal: AbortSignal,
): Promise<void> {
  let attempt = 0;
  let refreshed = false;
  while (!signal.aborted) {
    handlers.onStatus(attempt === 0 ? "connecting" : "retrying");
    try {
      const cursor = getCursor();
      const headers: Record<string, string> = { Accept: "text/event-stream" };
      const token = localStorage.getItem("access_token");
      if (token) headers.Authorization = `Bearer ${token}`;
      if (cursor > 0) headers["Last-Event-ID"] = String(cursor);
      const response = await fetch(`${API}${url}?after=${cursor}`, { headers, signal, credentials: "include" });
      if (response.status === 401 && !refreshed) {
        refreshed = true;
        if (await refreshToken()) continue;
      }
      if (response.status === 401 || response.status === 403) {
        handlers.onControl({ type: "unauthorized" });
        handlers.onStatus("closed", "auth");
        return;
      }
      if (!response.ok || !response.body) throw new Error(`HTTP ${response.status}`);
      handlers.onStatus("open");
      attempt = 0;
      refreshed = false;
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += value.replace(/\r\n/g, "\n");
        let split: number;
        while ((split = buffer.indexOf("\n\n")) !== -1) {
          const block = parseSseBlock(buffer.slice(0, split));
          buffer = buffer.slice(split + 2);
          if (!block?.data) continue;
          if (block.event === "control") {
            handlers.onControl(JSON.parse(block.data) as ControlMessage);
            await reader.cancel();
            handlers.onStatus("closed", "control");
            return;
          }
          handlers.onEvent(JSON.parse(block.data) as WorldEvent);
        }
      }
    } catch (error) {
      if (signal.aborted) break;
      handlers.onStatus("retrying", error instanceof Error ? error.message : String(error));
    }
    // Bounded exponential backoff with jitter.
    attempt += 1;
    const delay = Math.min(15_000, 500 * 2 ** Math.min(attempt, 5)) * (0.5 + Math.random() / 2);
    await new Promise((resolve) => setTimeout(resolve, delay));
  }
  handlers.onStatus("closed");
}
