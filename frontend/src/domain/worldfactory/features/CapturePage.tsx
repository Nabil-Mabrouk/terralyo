// Capture page driven by the World Factory browser agent (M5 visual QA).
//
// The agent opens /wf-capture?task=<id>&fence=<n> in its own Chromium and
// drives `window.__wfCapture`. The page requests the task's snapshot and
// blobs WITHOUT credentials: the agent intercepts those requests and adds
// its worker token itself (Playwright route), so the token never reaches
// page JavaScript. It renders the real three.js runtime (same code as the
// studio and play mode), then:
// - view(camera): frames one QA camera, draws, returns image statistics;
// - perf(job): walks the camera along a path, returns per-frame times;
// - diagnostics(): renderer counters, missing library materials, errors.
// Nothing is sent anywhere by the page: the agent reads results and uploads.

import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import type { Snapshot } from "../protocol/types";
import { SceneRuntime } from "../runtime/sceneRuntime";

const API = import.meta.env.VITE_API_URL ?? "";
const REMOTE = "/api/wf/v1/remote";

interface CaptureCamera {
  name: string;
  position: number[];
  target: number[];
  fov: number;
}

interface PerfJob {
  path: number[][];
  warmup_s: number;
  duration_s: number;
}

export interface CaptureApi {
  ready: boolean;
  error: string | null;
  revisionId: string | null;
  view(camera: CaptureCamera): Promise<Record<string, number>>;
  perf(job: PerfJob): Promise<{ frame_ms: number[]; duration_s: number; hidden_ms: number }>;
  diagnostics(): Record<string, unknown>;
}

declare global {
  interface Window {
    __wfCapture?: CaptureApi;
  }
}

function frames(n: number): Promise<void> {
  return new Promise((resolve) => {
    const step = (left: number) => (left <= 0 ? resolve() : requestAnimationFrame(() => step(left - 1)));
    step(n);
  });
}

/** Mean luma and clipping of the drawn canvas (downsampled to 160 px wide). */
export function imageStats(source: CanvasImageSource, width: number, height: number): Record<string, number> {
  const w = 160;
  const h = Math.max(1, Math.round((height / width) * w));
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return {};
  ctx.drawImage(source, 0, 0, w, h);
  const data = ctx.getImageData(0, 0, w, h).data;
  return lumaStats(data);
}

export function lumaStats(data: Uint8ClampedArray): Record<string, number> {
  let sum = 0;
  let sumSq = 0;
  let high = 0;
  let low = 0;
  const n = data.length / 4;
  for (let i = 0; i < data.length; i += 4) {
    const y = (0.2126 * data[i] + 0.7152 * data[i + 1] + 0.0722 * data[i + 2]) / 255;
    sum += y;
    sumSq += y * y;
    if (y > 0.98) high += 1;
    if (y < 0.02) low += 1;
  }
  const mean = sum / n;
  return {
    mean_luma: Number(mean.toFixed(4)),
    contrast: Number(Math.sqrt(Math.max(0, sumSq / n - mean * mean)).toFixed(4)),
    clipped_high: Number((high / n).toFixed(4)),
    clipped_low: Number((low / n).toFixed(4)),
  };
}

/** Point at distance `s` along a polyline. */
export function alongPath(path: number[][], s: number): { position: THREE.Vector3; ahead: THREE.Vector3 } {
  let left = s;
  for (let i = 0; i < path.length - 1; i += 1) {
    const a = new THREE.Vector3().fromArray(path[i]);
    const b = new THREE.Vector3().fromArray(path[i + 1]);
    const length = a.distanceTo(b);
    if (left <= length || i === path.length - 2) {
      const t = length > 0 ? Math.min(1, left / length) : 0;
      const position = a.clone().lerp(b, t);
      const ahead = b.clone().sub(a).normalize();
      return { position, ahead };
    }
    left -= length;
  }
  return { position: new THREE.Vector3().fromArray(path[0] ?? [0, 1.7, 0]), ahead: new THREE.Vector3(0, 0, -1) };
}

export function pathLength(path: number[][]): number {
  let total = 0;
  for (let i = 0; i < path.length - 1; i += 1) {
    total += new THREE.Vector3().fromArray(path[i]).distanceTo(new THREE.Vector3().fromArray(path[i + 1]));
  }
  return total;
}

export default function CapturePage() {
  const host = useRef<HTMLDivElement | null>(null);
  const [state, setState] = useState("Chargement…");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const task = params.get("task") ?? "";
    const fence = params.get("fence") ?? "";
    if (!host.current || !/^[0-9a-f-]{36}$/.test(task) || !/^\d+$/.test(fence)) {
      setState("Paramètres de capture invalides");
      return;
    }
    const errors: string[] = [];
    const base = `${API}${REMOTE}/tasks/${task}`;
    const fetchBlob = async (sha: string) => {
      const response = await fetch(`${base}/blobs/${sha}?fence=${fence}`, { credentials: "omit" });
      if (!response.ok) throw new Error(`blob ${sha.slice(0, 10)}: HTTP ${response.status}`);
      return response.arrayBuffer();
    };
    const runtime = new SceneRuntime(host.current, fetchBlob, { onError: (m) => errors.push(m) }, true, "play");
    const api: CaptureApi = {
      ready: false,
      error: null,
      revisionId: null,
      async view(camera) {
        runtime.setView(camera.position, camera.target, camera.fov);
        await frames(3); // shadows and late textures settle
        runtime.renderNow();
        const canvas = runtime.canvas;
        return imageStats(canvas, canvas.width, canvas.height);
      },
      async perf(job) {
        const length = pathLength(job.path);
        const speed = length / Math.max(1, job.duration_s);
        const times: number[] = [];
        // Wall-clock timing: a pass lasts warmup + duration whatever the frame
        // rate (slow hardware yields fewer, longer frames — that is the measure).
        const start = performance.now();
        let last = 0;
        // Time spent hidden: the browser then throttles frames to ~1 Hz, which
        // measures the window state, not the renderer (pass flagged invalid).
        let hiddenMs = 0;
        let hiddenSince = document.hidden ? start : 0;
        const onVisibility = () => {
          const t = performance.now();
          if (document.hidden) hiddenSince = t;
          else if (hiddenSince) { hiddenMs += t - hiddenSince; hiddenSince = 0; }
        };
        document.addEventListener("visibilitychange", onVisibility);
        await new Promise<void>((resolve) => {
          runtime.setFrameHook(() => {
            const now = performance.now();
            const elapsed = (now - start) / 1000;
            const measuring = elapsed > job.warmup_s;
            if (measuring && last) times.push(now - last);
            last = measuring ? now : 0;
            const s = measuring ? (elapsed - job.warmup_s) * speed : 0;
            const { position, ahead } = alongPath(job.path, s);
            runtime.camera.position.copy(position);
            runtime.camera.lookAt(position.clone().add(ahead));
            if (elapsed > job.warmup_s + job.duration_s) {
              runtime.setFrameHook(null);
              resolve();
            }
            return true;
          });
        });
        document.removeEventListener("visibilitychange", onVisibility);
        if (hiddenSince) hiddenMs += performance.now() - hiddenSince;
        return { frame_ms: times, duration_s: job.duration_s, hidden_ms: hiddenMs };
      },
      diagnostics() {
        const stats = runtime.stats();
        const gl = runtime.gl;
        const debug = gl.getExtension("WEBGL_debug_renderer_info");
        return {
          renderer: {
            draw_calls: stats.drawCalls,
            triangles: stats.triangles,
            geometries: stats.geometries,
            gpu: debug ? String(gl.getParameter(debug.UNMASKED_RENDERER_WEBGL)) : "inconnu",
            webgl: String(gl.getParameter(gl.VERSION)),
          },
          missing_materials: runtime.missingMaterials,
          console_errors: [...errors],
          loaded_bytes: stats.bytesLoaded,
          profile: {
            viewport: [runtime.canvas.width, runtime.canvas.height],
            device_pixel_ratio: window.devicePixelRatio,
            cpu_threads: navigator.hardwareConcurrency,
            memory_gb: (navigator as Navigator & { deviceMemory?: number }).deviceMemory ?? null,
            browser: navigator.userAgent.match(/(Chrome|Firefox|Edg)\/[\d.]+/)?.[0] ?? "inconnu",
          },
        };
      },
    };
    window.__wfCapture = api;
    let cancelled = false;
    (async () => {
      try {
        const response = await fetch(`${base}/snapshot?fence=${fence}`, { credentials: "omit" });
        if (!response.ok) throw new Error(`snapshot: HTTP ${response.status}`);
        const body = (await response.json()) as { snapshot: Snapshot };
        await runtime.reconcile(body.snapshot);
        if (cancelled) return;
        await runtime.warmUp();
        if (cancelled) return;
        api.revisionId = body.snapshot.revision_id;
        api.ready = true;
        setState(`Révision ${body.snapshot.revision_id.slice(0, 8)} prête`);
      } catch (error) {
        api.error = String(error);
        setState(`Erreur : ${String(error)}`);
      }
    })();
    return () => {
      cancelled = true;
      delete window.__wfCapture;
      runtime.dispose();
    };
  }, []);

  return (
    // Above the chassis layout (navbar, footer): captures show the scene only.
    <div style={{ position: "fixed", inset: 0, background: "#000", zIndex: 2147483000 }}>
      <div ref={host} style={{ position: "absolute", inset: 0 }} data-testid="wf-capture-host" />
      <div data-testid="wf-capture-state" style={{ position: "absolute", left: -10000 }}>{state}</div>
    </div>
  );
}
