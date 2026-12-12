// Imperative three.js runtime, separate from React rendering.
// - reconcile(snapshot): preload every needed blob, then apply all changes in
//   one synchronous step at a frame boundary (atomic swap);
// - entities are keyed by stable entity_id; untouched objects keep their
//   handles; the camera is never reset after the first framing;
// - a failed load keeps the previous mesh and reports the error;
// - renderedRevision trails the canonical revision while assets load.

import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { SceneEntity, Snapshot } from "../protocol/types";
import { AssetPool } from "./assetPool";

interface EntityNode {
  container: THREE.Group; // carries the entity transform
  mesh: THREE.Object3D | null; // pooled clone
  sha: string | null;
  parentId: string | null;
  json: string;
}

export interface RuntimeCallbacks {
  onRendered?: (revisionId: string) => void;
  onError?: (message: string) => void;
  onSelect?: (entityId: string | null) => void;
}

const DEG = Math.PI / 180;
const HIGHLIGHT = new THREE.Color("#e3a946");

export class SceneRuntime {
  readonly scene = new THREE.Scene();
  readonly camera = new THREE.PerspectiveCamera(55, 1, 0.1, 2000);
  private renderer: THREE.WebGLRenderer;
  private controls: OrbitControls;
  private root = new THREE.Group();
  private nodes = new Map<string, EntityNode>();
  private pool: AssetPool;
  private sun = new THREE.DirectionalLight("#fff4e0", 2.4);
  private generation = 0;
  private framed = false;
  private disposed = false;
  private frame = 0;
  private highlights: { helper: THREE.Box3Helper; until: number }[] = [];
  private selection: THREE.Box3Helper | null = null;
  private resizeObserver: ResizeObserver;
  // Render on demand only (camera moved, scene changed, highlight active):
  // an idle studio costs no GPU/CPU — essential on laptops and software GL.
  private dirty = true;
  renderedRevision: string | null = null;

  constructor(
    private host: HTMLElement,
    fetchBlob: (sha: string, signal?: AbortSignal) => Promise<ArrayBuffer>,
    private callbacks: RuntimeCallbacks = {},
    private reducedMotion = false,
  ) {
    this.pool = new AssetPool(fetchBlob);
    this.renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.domElement.setAttribute("data-testid", "wf-viewport-canvas");
    host.appendChild(this.renderer.domElement);

    this.scene.background = new THREE.Color("#9fb6c9");
    this.scene.fog = new THREE.Fog("#9fb6c9", 180, 600);
    this.scene.add(new THREE.HemisphereLight("#dfe9f3", "#4a4a3a", 0.9));
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    const s = this.sun.shadow.camera;
    s.left = -70; s.right = 70; s.top = 70; s.bottom = -70; s.far = 400;
    this.scene.add(this.sun, this.sun.target);
    this.scene.add(this.root);
    this.addCalibration();

    this.camera.position.set(70, 55, 85);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = !reducedMotion;
    this.controls.maxPolarAngle = Math.PI * 0.495;
    this.controls.target.set(0, 0, 0);
    this.controls.addEventListener("change", this.invalidate);

    this.renderer.domElement.addEventListener("pointerup", this.onPointerUp);
    this.renderer.domElement.addEventListener("pointerdown", this.onPointerDown);
    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(host);
    this.resize();
    this.loop();
  }

  /** 1 m grid, 1 m reference cube at the origin and a north (-Z) marker. */
  private addCalibration() {
    const grid = new THREE.GridHelper(120, 120, "#56606b", "#7b8590");
    (grid.material as THREE.Material).transparent = true;
    (grid.material as THREE.Material).opacity = 0.35;
    grid.position.y = 0.02;
    grid.name = "calibration-grid";
    this.scene.add(grid);
    const cube = new THREE.Mesh(
      new THREE.BoxGeometry(1, 1, 1),
      new THREE.MeshStandardMaterial({ color: "#e8e8e8", roughness: 0.6 }),
    );
    cube.position.set(0, 0.5, 0);
    cube.name = "calibration-cube-1m";
    cube.castShadow = true;
    this.scene.add(cube);
    const north = new THREE.ArrowHelper(new THREE.Vector3(0, 0, -1), new THREE.Vector3(0, 0.05, 0), 6, "#c44", 1.2, 0.8);
    north.name = "north-marker";
    this.scene.add(north);
  }

  private resize() {
    const { clientWidth: w, clientHeight: h } = this.host;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    this.renderer.domElement.style.width = "100%";
    this.renderer.domElement.style.height = "100%";
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.dirty = true;
  }

  private invalidate = () => {
    this.dirty = true;
  };

  private loop = () => {
    if (this.disposed) return;
    this.frame = requestAnimationFrame(this.loop);
    this.controls.update(); // emits "change" while damping -> invalidate
    const now = performance.now();
    const before = this.highlights.length;
    this.highlights = this.highlights.filter((h) => {
      if (now < h.until) return true;
      this.scene.remove(h.helper);
      h.helper.geometry.dispose();
      (h.helper.material as THREE.Material).dispose();
      return false;
    });
    if (this.highlights.length !== before) this.dirty = true;
    if (!this.dirty) return;
    this.dirty = false;
    this.renderer.render(this.scene, this.camera);
  };

  private nextFrame(): Promise<void> {
    return new Promise((resolve) => requestAnimationFrame(() => resolve()));
  }

  setEnvironment(environment: Record<string, unknown>) {
    const sun = (environment.sun ?? {}) as { azimuth_deg?: number; elevation_deg?: number };
    const az = (sun.azimuth_deg ?? 200) * DEG;
    const el = (sun.elevation_deg ?? 40) * DEG;
    const d = 150;
    // Azimuth measured from north (-Z) clockwise towards east (+X).
    this.sun.position.set(Math.sin(az) * Math.cos(el) * d, Math.sin(el) * d, -Math.cos(az) * Math.cos(el) * d);
    this.sun.target.position.set(0, 0, 0);
  }

  /** Bring the scene to `snapshot`. Concurrent calls: the latest wins. */
  async reconcile(snapshot: Snapshot, highlightIds: string[] = []): Promise<void> {
    const generation = ++this.generation;
    const wanted = new Map(snapshot.entities.map((e) => [e.entity_id, e]));
    const shaFor = (e: SceneEntity) => snapshot.assets[e.asset_ref]?.sha256 ?? null;

    // 1. Preload everything needed BEFORE touching the scene.
    const needed = new Set<string>();
    for (const entity of wanted.values()) {
      const sha = shaFor(entity);
      if (sha) needed.add(sha);
    }
    const failed = new Set<string>();
    await Promise.all(
      [...needed].map((sha) =>
        this.pool.load(sha).catch((error: unknown) => {
          failed.add(sha);
          this.callbacks.onError?.(`Chargement de l'asset ${sha.slice(0, 10)} impossible : ${String(error)}`);
        }),
      ),
    );
    if (generation !== this.generation || this.disposed) return; // superseded
    await this.nextFrame();
    if (generation !== this.generation || this.disposed) return;

    // 2. Apply all changes synchronously (atomic swap at a frame boundary).
    for (const [id, node] of [...this.nodes]) {
      if (!wanted.has(id)) this.removeNode(id, node);
    }
    for (const entity of wanted.values()) {
      const json = JSON.stringify(entity) + "|" + shaFor(entity);
      let node = this.nodes.get(entity.entity_id);
      if (node && node.json === json) continue; // untouched: same handle
      if (!node) {
        const container = new THREE.Group();
        container.name = entity.entity_id;
        container.userData.entityId = entity.entity_id;
        node = { container, mesh: null, sha: null, parentId: null, json: "" };
        this.nodes.set(entity.entity_id, node);
      }
      const sha = shaFor(entity);
      if (sha && sha !== node.sha && !failed.has(sha)) {
        const mesh = this.pool.acquire(sha); // acquire new before releasing old
        if (node.mesh) node.container.remove(node.mesh);
        if (node.sha) this.pool.release(node.sha);
        node.container.add(mesh);
        node.mesh = mesh;
        node.sha = sha;
      }
      const t = entity.transform;
      node.container.position.fromArray(t.position_m);
      node.container.rotation.set(t.rotation_deg[0] * DEG, t.rotation_deg[1] * DEG, t.rotation_deg[2] * DEG, "XYZ");
      node.container.scale.fromArray(t.scale);
      node.parentId = entity.parent_id;
      node.json = failed.has(sha ?? "") ? "" : json;
    }
    for (const node of this.nodes.values()) {
      const parent = node.parentId ? this.nodes.get(node.parentId)?.container ?? this.root : this.root;
      if (node.container.parent !== parent) parent.add(node.container);
    }
    this.setEnvironment(snapshot.environment);
    this.renderedRevision = snapshot.revision_id;
    this.dirty = true;
    if (!this.framed && wanted.size > 0) this.frameAll();
    if (!this.reducedMotion) this.highlight(highlightIds);
    this.callbacks.onRendered?.(snapshot.revision_id);
  }

  private removeNode(id: string, node: EntityNode) {
    node.container.removeFromParent();
    // Re-home children that still exist (they will be re-parented below).
    for (const child of [...node.container.children]) {
      if (child !== node.mesh) this.root.add(child);
    }
    if (node.mesh) node.container.remove(node.mesh);
    if (node.sha) this.pool.release(node.sha);
    this.nodes.delete(id);
  }

  private frameAll() {
    const box = new THREE.Box3().setFromObject(this.root);
    if (box.isEmpty()) return;
    const size = box.getSize(new THREE.Vector3()).length();
    const center = box.getCenter(new THREE.Vector3());
    this.controls.target.copy(center);
    this.camera.position.copy(center).add(new THREE.Vector3(0.55, 0.45, 0.7).multiplyScalar(size * 0.85));
    this.framed = true;
  }

  private highlight(ids: string[]) {
    const until = performance.now() + 1600;
    for (const id of ids) {
      const node = this.nodes.get(id);
      if (!node) continue;
      const box = new THREE.Box3().setFromObject(node.container);
      if (box.isEmpty()) continue;
      const helper = new THREE.Box3Helper(box, HIGHLIGHT);
      this.scene.add(helper);
      this.highlights.push({ helper, until });
    }
  }

  select(entityId: string | null) {
    if (this.selection) {
      this.scene.remove(this.selection);
      this.selection.geometry.dispose();
      this.selection = null;
      this.dirty = true;
    }
    const node = entityId ? this.nodes.get(entityId) : undefined;
    if (!node) return;
    const box = new THREE.Box3().setFromObject(node.container);
    this.selection = new THREE.Box3Helper(box, new THREE.Color("#78c9b5"));
    this.scene.add(this.selection);
    this.dirty = true;
  }

  focus(entityId: string) {
    const node = this.nodes.get(entityId);
    if (!node) return;
    const box = new THREE.Box3().setFromObject(node.container);
    const center = box.getCenter(new THREE.Vector3());
    const offset = this.camera.position.clone().sub(this.controls.target);
    this.controls.target.copy(center);
    this.camera.position.copy(center).add(offset);
    this.dirty = true;
  }

  private downAt: { x: number; y: number } | null = null;

  private onPointerDown = (event: PointerEvent) => {
    this.downAt = { x: event.clientX, y: event.clientY };
  };

  private onPointerUp = (event: PointerEvent) => {
    if (!this.downAt) return;
    const moved = Math.hypot(event.clientX - this.downAt.x, event.clientY - this.downAt.y);
    this.downAt = null;
    if (moved > 4) return; // orbit drag, not a click
    const rect = this.renderer.domElement.getBoundingClientRect();
    const pointer = new THREE.Vector2(
      ((event.clientX - rect.left) / rect.width) * 2 - 1,
      -((event.clientY - rect.top) / rect.height) * 2 + 1,
    );
    const ray = new THREE.Raycaster();
    ray.setFromCamera(pointer, this.camera);
    const hit = ray.intersectObject(this.root, true)[0];
    let object: THREE.Object3D | null = hit?.object ?? null;
    while (object && !object.userData.entityId) object = object.parent;
    this.callbacks.onSelect?.((object?.userData.entityId as string | undefined) ?? null);
  };

  stats() {
    const info = this.renderer.info;
    return {
      entities: this.nodes.size,
      drawCalls: info.render.calls,
      triangles: info.render.triangles,
      geometries: info.memory.geometries,
      ...this.pool.stats(),
    };
  }

  capture(): string {
    this.renderer.render(this.scene, this.camera);
    return this.renderer.domElement.toDataURL("image/png");
  }

  dispose() {
    this.disposed = true;
    cancelAnimationFrame(this.frame);
    this.resizeObserver.disconnect();
    this.renderer.domElement.removeEventListener("pointerup", this.onPointerUp);
    this.renderer.domElement.removeEventListener("pointerdown", this.onPointerDown);
    this.controls.removeEventListener("change", this.invalidate);
    for (const [id, node] of [...this.nodes]) this.removeNode(id, node);
    this.pool.disposeAll();
    this.controls.dispose();
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }
}
