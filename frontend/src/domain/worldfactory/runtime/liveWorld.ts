// Live world controller: canonical state from snapshot + durable events.
// - the cursor advances only after an event is validated by the reducer;
// - gap / stale base / control resync -> reload snapshot, resume after its
//   watermark (no hole between snapshot and subscription);
// - history mode freezes the displayed revision while the live head keeps
//   being tracked off-screen ("N nouvelles révisions").
// React subscribes via useSyncExternalStore; no per-frame state here.

import { openEventStream, wfApi } from "../api/client";
import { applyEvent, ResyncRequired } from "../protocol/reducer";
import type { RevisionCommittedPayload, Snapshot, WorldEvent } from "../protocol/types";

export type StreamStatus = "connecting" | "open" | "retrying" | "closed";

export interface Highlight {
  revisionId: string;
  entityIds: string[];
  reason: string;
  at: number;
}

export interface LiveState {
  live: Snapshot | null; // canonical work head
  displayed: Snapshot | null; // what the viewport shows (live or historical)
  mode: "live" | "history";
  historyRevisionId: string | null;
  newRevisionsWhileAway: number;
  events: WorldEvent[]; // most recent first, bounded
  stream: StreamStatus;
  streamDetail?: string;
  lastHighlight: Highlight | null;
  resyncCount: number;
  error: string | null;
  revisionsVersion: number; // bumps when the timeline must refetch
}

const MAX_EVENTS = 400;

export class LiveWorld {
  private state: LiveState = {
    live: null, displayed: null, mode: "live", historyRevisionId: null,
    newRevisionsWhileAway: 0, events: [], stream: "connecting", lastHighlight: null,
    resyncCount: 0, error: null, revisionsVersion: 0,
  };
  private listeners = new Set<() => void>();
  private abort: AbortController | null = null;
  private stopped = false;

  constructor(private worldId: string, private branchId: string) {}

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  getState = () => this.state;

  private set(patch: Partial<LiveState>) {
    this.state = { ...this.state, ...patch };
    for (const listener of this.listeners) listener();
  }

  async start(): Promise<void> {
    this.stopped = false;
    await this.resync(false);
  }

  stop(): void {
    this.stopped = true;
    this.abort?.abort();
  }

  private get eventsUrl() {
    return `/api/wf/v1/worlds/${this.worldId}/branches/${this.branchId}/events`;
  }

  private async resync(count = true): Promise<void> {
    this.abort?.abort();
    if (this.stopped) return;
    try {
      const snapshot = await wfApi.snapshot(this.worldId, this.branchId);
      if (this.stopped) return;
      this.set({
        live: snapshot,
        displayed: this.state.mode === "live" ? snapshot : this.state.displayed,
        resyncCount: this.state.resyncCount + (count ? 1 : 0),
        error: null,
        revisionsVersion: this.state.revisionsVersion + 1,
      });
    } catch (error) {
      this.set({ error: error instanceof Error ? error.message : String(error) });
      if (!this.stopped) setTimeout(() => void this.resync(count), 3000);
      return;
    }
    const controller = new AbortController();
    this.abort = controller;
    void openEventStream(
      this.eventsUrl,
      () => this.state.live?.event_watermark ?? 0,
      {
        // Callbacks from a superseded stream are ignored.
        onEvent: (event) => {
          if (this.abort === controller) this.onEvent(event);
        },
        onControl: (message) => {
          if (this.abort !== controller) return;
          if (message.type === "resync_required") void this.resync();
          else this.set({ error: "Session expirée : reconnectez-vous." });
        },
        onStatus: (stream, detail) => {
          if (this.abort === controller) this.set({ stream, streamDetail: detail });
        },
      },
      controller.signal,
    );
  }

  private onEvent(event: WorldEvent): void {
    const live = this.state.live;
    if (!live) return;
    let next: Snapshot;
    try {
      next = applyEvent(live, event);
    } catch (error) {
      if (error instanceof ResyncRequired) {
        void this.resync();
        return;
      }
      throw error;
    }
    if (next === live) return; // duplicate
    const events = [event, ...this.state.events].slice(0, MAX_EVENTS);
    const patch: Partial<LiveState> = { live: next, events };
    if (event.type === "revision.committed" || event.type === "revision.stable") {
      patch.revisionsVersion = this.state.revisionsVersion + 1;
    }
    if (event.type === "revision.committed") {
      const payload = event.payload as unknown as RevisionCommittedPayload;
      if (this.state.mode === "live") {
        patch.displayed = next;
        patch.lastHighlight = {
          revisionId: payload.revision_id,
          entityIds: payload.impact?.entities ?? payload.operations
            .flatMap((op) => (op.op === "entity.upsert" ? [op.entity.entity_id] : [])),
          reason: payload.reason,
          at: Date.now(),
        };
      } else {
        patch.newRevisionsWhileAway = this.state.newRevisionsWhileAway + 1;
      }
    } else if (this.state.mode === "live") {
      patch.displayed = next;
    }
    this.set(patch);
  }

  async showRevision(revisionId: string): Promise<void> {
    if (revisionId === this.state.live?.revision_id) {
      this.backToLive();
      return;
    }
    const historical = await wfApi.snapshot(this.worldId, this.branchId, revisionId);
    this.set({
      mode: "history",
      historyRevisionId: revisionId,
      displayed: historical,
      newRevisionsWhileAway: this.state.mode === "history" ? this.state.newRevisionsWhileAway : 0,
    });
  }

  backToLive(): void {
    this.set({ mode: "live", historyRevisionId: null, displayed: this.state.live,
      newRevisionsWhileAway: 0 });
  }
}
