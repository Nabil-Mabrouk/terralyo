// Imperative three.js runtime, separate from React rendering.
// - reconcile(snapshot): preload every needed blob, then apply all changes in
//   one synchronous step at a frame boundary (atomic swap);
// - entities are keyed by stable entity_id; untouched objects keep their
//   handles; the camera is never reset after the first framing;
// - a failed load keeps the previous mesh and reports the error;
// - renderedRevision trails the canonical revision while assets load;
// - overrides.material gives the entity its OWN material copies (the pooled
//   template stays shared and untouched); audio components get a marker and,
//   once the user enables sound (browser gesture), a positional source.
// - mode "play" (M4): no orbit controls, no calibration helpers, no audio
//   markers; continuous rendering driven by a frame hook (the play runtime);
//   entities flagged components.play.hidden are not drawn.
// - environment (M5): a bound material library (shared PBR materials swapped
//   by name), a physical sky HDR (background + image-based lighting, sun
//   intensity normalised by the Blender job) and the exposure; all loaded
//   BEFORE the atomic swap, like the entity assets.

import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { HDRLoader } from "three/examples/jsm/loaders/HDRLoader.js";
import type { SceneEntity, Snapshot } from "../protocol/types";
import { AssetPool } from "./assetPool";

interface EntityNode {
  container: THREE.Group; // carries the entity transform
  mesh: THREE.Object3D | null; // pooled clone
  sha: string | null;
  parentId: string | null;
  json: string;
  ownMaterials: THREE.Material[]; // override copies, disposed with the node
}

interface MaterialOverride {
  base_color?: number[];
  roughness?: number;
}

interface SkyComponent {
  asset_ref?: string;
  sun_intensity?: number;
  environment_intensity?: number;
  horizon_rgb?: number[];
}

interface AudioComponent {
  asset_ref: string;
  gain?: number;
  loop?: boolean;
  radius_m?: number;
  label?: string;
}

interface AudioSource {
  marker: THREE.Object3D;
  sound: THREE.PositionalAudio | null;
  key: string;
}

export type RuntimeMode = "studio" | "play";

export interface RuntimeCallbacks {
  onRendered?: (revisionId: string) => void;
  onError?: (message: string) => void;
  onSelect?: (entityId: string | null) => void;
}

const DEG = Math.PI / 180;
// Shared (pooled) material of each cloned mesh, kept outside userData (which
// three.js deep-copies as JSON on clone).
const sharedMaterials = new WeakMap<THREE.Mesh, THREE.Material | THREE.Material[]>();
const HIGHLIGHT = new THREE.Color("#e3a946");

export class SceneRuntime {
  readonly scene = new THREE.Scene();
  readonly camera = new THREE.PerspectiveCamera(55, 1, 0.1, 2000);
  private renderer: THREE.WebGLRenderer;
  private controls: OrbitControls | null = null;
  private root = new THREE.Group();
  private nodes = new Map<string, EntityNode>();
  private pool: AssetPool;
  private sun = new THREE.DirectionalLight("#fff4e0", 2.4);
  private hemisphere = new THREE.HemisphereLight("#dfe9f3", "#4a4a3a", 0.9);
  private librarySha: string | null = null;
  private skySha: string | null = null;
  private skyTexture: THREE.DataTexture | null = null;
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
  private audioRoot = new THREE.Group();
  private audioSources = new Map<string, AudioSource>();
  private listener: THREE.AudioListener | null = null;
  private audioBuffers = new Map<string, Promise<AudioBuffer>>();
  private lastSnapshot: Snapshot | null = null;
  private frameHook: ((dt: number) => boolean | void) | null = null;
  private lastFrameAt = 0;
  private suspended = false;
  private mutedAudio = new Set<string>();
  private hiddenEntities = new Set<string>();
  renderedRevision: string | null = null;

  constructor(
    private host: HTMLElement,
    private fetchBlob: (sha: string, signal?: AbortSignal) => Promise<ArrayBuffer>,
    private callbacks: RuntimeCallbacks = {},
    private reducedMotion = false,
    readonly mode: RuntimeMode = "studio",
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
    this.scene.add(this.hemisphere);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    const s = this.sun.shadow.camera;
    s.left = -70; s.right = 70; s.top = 70; s.bottom = -70; s.far = 400;
    this.scene.add(this.sun, this.sun.target);
    this.scene.add(this.root);
    this.audioRoot.name = "audio-sources";
    this.scene.add(this.audioRoot);
    if (mode === "studio") {
      this.addCalibration();
      this.camera.position.set(70, 55, 85);
      this.controls = new OrbitControls(this.camera, this.renderer.domElement);
      this.controls.enableDamping = !reducedMotion;
      this.controls.maxPolarAngle = Math.PI * 0.495;
      this.controls.target.set(0, 0, 0);
      this.controls.addEventListener("change", this.invalidate);
      this.renderer.domElement.addEventListener("pointerup", this.onPointerUp);
      this.renderer.domElement.addEventListener("pointerdown", this.onPointerDown);
    } else {
      this.camera.fov = 70;
      this.camera.near = 0.05;
      this.camera.rotation.order = "YXZ";
      this.camera.updateProjectionMatrix();
      this.audioRoot.visible = false; // markers are a studio aid, sounds still play
      this.renderer.domElement.setAttribute("data-testid", "wf-play-canvas");
    }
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
    const now = performance.now();
    if (this.suspended) {
      this.lastFrameAt = now;
      return;
    }
    if (this.frameHook) {
      const dt = this.lastFrameAt ? Math.min(0.25, (now - this.lastFrameAt) / 1000) : 0;
      // The hook returns false when nothing moved (paused game): no redraw.
      if (this.frameHook(dt) !== false) this.dirty = true;
    }
    this.lastFrameAt = now;
    this.controls?.update(); // emits "change" while damping -> invalidate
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

  /** Called every frame before rendering (play mode); null = render on demand. */
  setFrameHook(hook: ((dt: number) => boolean | void) | null) {
    this.frameHook = hook;
    this.lastFrameAt = 0;
    this.dirty = true;
  }

  /** Stop rendering (hidden studio viewport while playing). */
  setSuspended(suspended: boolean) {
    this.suspended = suspended;
    this.dirty = true;
  }

  get canvas(): HTMLCanvasElement {
    return this.renderer.domElement;
  }

  entityContainer(entityId: string): THREE.Object3D | undefined {
    return this.nodes.get(entityId)?.container;
  }

  entityMesh(entityId: string): THREE.Object3D | null {
    return this.nodes.get(entityId)?.mesh ?? null;
  }

  /** Runtime-only visibility (picked-up objects); survives reconcile. */
  setEntityVisible(entityId: string, visible: boolean) {
    if (visible) this.hiddenEntities.delete(entityId);
    else this.hiddenEntities.add(entityId);
    const node = this.nodes.get(entityId);
    if (node?.mesh) node.mesh.visible = visible;
    this.dirty = true;
  }

  /** Runtime-only mute of one entity's ambience (activate interaction). */
  setEntityAudio(entityId: string, on: boolean) {
    if (on) this.mutedAudio.delete(entityId);
    else this.mutedAudio.add(entityId);
    const sound = this.audioSources.get(entityId)?.sound;
    if (sound) {
      if (on && !sound.isPlaying) sound.play();
      if (!on && sound.isPlaying) sound.pause();
    }
  }

  audioPlaying(entityId: string): boolean {
    return Boolean(this.audioSources.get(entityId)?.sound?.isPlaying);
  }

  /** Nearest VISIBLE entity hit along a ray (three.js ignores visibility). */
  raycastEntity(origin: THREE.Vector3, direction: THREE.Vector3, far: number): { entityId: string; distance: number } | null {
    const ray = new THREE.Raycaster(origin, direction, 0, far);
    for (const hit of ray.intersectObject(this.root, true)) {
      let visible = true;
      let entityId: string | null = null;
      for (let o: THREE.Object3D | null = hit.object; o; o = o.parent) {
        if (!o.visible) visible = false;
        if (!entityId && o.userData.entityId) entityId = o.userData.entityId as string;
      }
      if (visible && entityId) return { entityId, distance: hit.distance };
    }
    return null;
  }

  get audioContextState(): string {
    return this.listener?.context.state ?? "none";
  }

  /** Short procedural feedback sound at a world position (needs sound enabled). */
  playFeedback(position: THREE.Vector3, kind: "door" | "pickup" | "toggle" | "denied") {
    const listener = this.listener;
    if (!listener) return;
    const context = listener.context;
    const seconds = kind === "door" ? 0.35 : 0.18;
    const buffer = context.createBuffer(1, Math.floor(context.sampleRate * seconds), context.sampleRate);
    const data = buffer.getChannelData(0);
    const base = kind === "pickup" ? 880 : kind === "toggle" ? 520 : kind === "denied" ? 160 : 140;
    for (let i = 0; i < data.length; i += 1) {
      const t = i / context.sampleRate;
      const envelope = Math.exp(-t * (kind === "door" ? 9 : 22));
      const tone = Math.sin(2 * Math.PI * base * t * (kind === "pickup" ? 1 + t * 2 : 1));
      const grain = kind === "door" ? (Math.random() * 2 - 1) * 0.5 : 0;
      data[i] = (tone * 0.6 + grain) * envelope * 0.5;
    }
    const sound = new THREE.PositionalAudio(listener);
    sound.setBuffer(buffer);
    sound.setRefDistance(2);
    sound.position.copy(position);
    this.scene.add(sound);
    sound.play();
    window.setTimeout(() => {
      if (sound.isPlaying) sound.stop();
      sound.disconnect();
      sound.removeFromParent();
    }, seconds * 1000 + 100);
  }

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
    const lighting = (environment.lighting ?? {}) as { exposure?: number };
    this.renderer.toneMappingExposure = typeof lighting.exposure === "number" ? lighting.exposure : 1;
    const sky = (environment.sky ?? null) as SkyComponent | null;
    if (this.skyTexture && sky && typeof sky === "object") {
      // Physical sky: irradiance on the ground (sky + sun) normalised to π.
      this.scene.background = this.skyTexture;
      this.scene.environment = this.skyTexture;
      this.scene.environmentIntensity = sky.environment_intensity ?? 1;
      this.hemisphere.intensity = 0;
      this.sun.color.set("#ffffff");
      this.sun.intensity = sky.sun_intensity ?? 3;
      const h = sky.horizon_rgb;
      if (h && this.scene.fog) (this.scene.fog as THREE.Fog).color.setRGB(h[0], h[1], h[2], THREE.LinearSRGBColorSpace);
    } else {
      this.scene.background = new THREE.Color("#9fb6c9");
      this.scene.environment = null;
      this.hemisphere.intensity = 0.9;
      this.sun.color.set("#fff4e0");
      this.sun.intensity = 2.4;
      if (this.scene.fog) (this.scene.fog as THREE.Fog).color.set("#9fb6c9");
    }
  }

  /** Material library + sky of the snapshot, loaded before the swap. */
  private async loadEnvironment(snapshot: Snapshot): Promise<{ library: Map<string, THREE.Material> | null | undefined; sky: THREE.DataTexture | null | undefined; skySha: string | null; libSha: string | null }> {
    const env = snapshot.environment as { materials?: { library?: string }; sky?: SkyComponent | string };
    const libRef = env.materials?.library;
    const libSha = libRef ? snapshot.assets[libRef]?.sha256 ?? null : null;
    let library: Map<string, THREE.Material> | null | undefined; // undefined: unchanged
    if (libSha !== this.librarySha) {
      library = null;
      if (libSha) {
        try {
          library = await this.pool.loadLibrary(libSha);
        } catch (error) {
          this.callbacks.onError?.(`Bibliothèque de matériaux illisible : ${String(error)}`);
        }
      }
    }
    const skyRef = typeof env.sky === "object" && env.sky ? env.sky.asset_ref : undefined;
    const skySha = skyRef ? snapshot.assets[skyRef]?.sha256 ?? null : null;
    let sky: THREE.DataTexture | null | undefined;
    if (skySha !== this.skySha) {
      sky = null;
      if (skySha) {
        try {
          const buffer = await this.fetchBlob(skySha);
          const data = new HDRLoader().setDataType(THREE.HalfFloatType).parse(buffer);
          const texture = new THREE.DataTexture(data.data, data.width, data.height, THREE.RGBAFormat, data.type);
          texture.mapping = THREE.EquirectangularReflectionMapping;
          texture.colorSpace = THREE.LinearSRGBColorSpace;
          texture.minFilter = THREE.LinearFilter;
          texture.magFilter = THREE.LinearFilter;
          texture.generateMipmaps = false;
          texture.flipY = true;
          texture.needsUpdate = true;
          sky = texture;
        } catch (error) {
          this.callbacks.onError?.(`Ciel HDR illisible : ${String(error)}`);
        }
      }
    }
    return { library, sky, skySha, libSha };
  }

  /** Bring the scene to `snapshot`. Concurrent calls: the latest wins. */
  async reconcile(snapshot: Snapshot, highlightIds: string[] = []): Promise<void> {
    const generation = ++this.generation;
    const wanted = new Map(snapshot.entities.map((e) => [e.entity_id, e]));
    const shaFor = (e: SceneEntity) => snapshot.assets[e.asset_ref]?.sha256 ?? null;

    // 1. Preload everything needed BEFORE touching the scene.
    const environment = await this.loadEnvironment(snapshot);
    if (generation !== this.generation || this.disposed) return;
    const libraryChanged = environment.library !== undefined;
    if (libraryChanged) this.pool.setLibrary(environment.library ?? null);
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
    if (libraryChanged) {
      this.librarySha = environment.library ? environment.libSha : null;
      for (const node of this.nodes.values()) node.json = ""; // re-clone with the new materials
      for (const node of this.nodes.values()) {
        if (!node.sha || !node.mesh) continue;
        const fresh = this.pool.acquire(node.sha);
        node.container.remove(node.mesh);
        this.pool.release(node.sha);
        node.container.add(fresh);
        node.mesh = fresh;
        node.ownMaterials = [];
      }
    }
    if (environment.sky !== undefined) {
      this.skyTexture?.dispose();
      this.skyTexture = environment.sky;
      this.skySha = environment.skySha;
    }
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
        node = { container, mesh: null, sha: null, parentId: null, json: "", ownMaterials: [] };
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
        node.ownMaterials = []; // fresh clone carries the shared materials
      }
      this.applyMaterialOverride(node, entity.overrides?.material as MaterialOverride | undefined);
      const t = entity.transform;
      node.container.position.fromArray(t.position_m);
      node.container.rotation.set(t.rotation_deg[0] * DEG, t.rotation_deg[1] * DEG, t.rotation_deg[2] * DEG, "XYZ");
      node.container.scale.fromArray(t.scale);
      node.parentId = entity.parent_id;
      node.json = failed.has(sha ?? "") ? "" : json;
      const hidden = this.mode === "play" && Boolean((entity.components as { play?: { hidden?: boolean } }).play?.hidden);
      if (node.mesh) node.mesh.visible = !hidden && !this.hiddenEntities.has(entity.entity_id);
    }
    for (const node of this.nodes.values()) {
      const parent = node.parentId ? this.nodes.get(node.parentId)?.container ?? this.root : this.root;
      if (node.container.parent !== parent) parent.add(node.container);
    }
    this.setEnvironment(snapshot.environment);
    this.lastSnapshot = snapshot;
    this.syncAudio(snapshot);
    this.renderedRevision = snapshot.revision_id;
    this.dirty = true;
    if (this.mode === "studio" && !this.framed && wanted.size > 0) this.frameAll();
    if (this.mode === "studio" && !this.reducedMotion) this.highlight(highlightIds);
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
    for (const material of node.ownMaterials) material.dispose();
    this.nodes.delete(id);
  }

  /** Per-entity material copies; restoring shared materials when removed. */
  private applyMaterialOverride(node: EntityNode, override: MaterialOverride | undefined) {
    if (!node.mesh) return;
    for (const material of node.ownMaterials) material.dispose();
    node.ownMaterials = [];
    node.mesh.traverse((object) => {
      const mesh = object as THREE.Mesh;
      if (!mesh.isMesh) return;
      if (!sharedMaterials.has(mesh)) sharedMaterials.set(mesh, mesh.material);
      const shared = sharedMaterials.get(mesh)!;
      if (!override) {
        mesh.material = shared;
        return;
      }
      const base = Array.isArray(shared) ? shared[0] : shared;
      const own = (base as THREE.MeshStandardMaterial).clone();
      if (override.base_color) own.color.setRGB(override.base_color[0], override.base_color[1], override.base_color[2]);
      if (typeof override.roughness === "number") own.roughness = override.roughness;
      mesh.material = own;
      node.ownMaterials.push(own);
    });
  }

  // ------------------------------------------------------------------ audio

  /** Markers for every sound source; positional audio only when enabled. */
  private syncAudio(snapshot: Snapshot) {
    const wanted = new Map<string, AudioComponent>();
    for (const entity of snapshot.entities) {
      const audio = (entity.components as { audio?: AudioComponent }).audio;
      if (audio?.asset_ref && snapshot.assets[audio.asset_ref]) wanted.set(entity.entity_id, audio);
    }
    for (const [id, source] of [...this.audioSources]) {
      if (!wanted.has(id)) this.removeAudio(id, source);
    }
    this.root.updateMatrixWorld(true);
    for (const [id, audio] of wanted) {
      const sha = snapshot.assets[audio.asset_ref].sha256;
      const key = `${sha}|${audio.gain ?? 1}|${audio.radius_m ?? 20}|${audio.loop !== false}`;
      let source = this.audioSources.get(id);
      if (source && source.key !== key) {
        this.removeAudio(id, source);
        source = undefined;
      }
      if (!source) {
        const marker = new THREE.Group();
        marker.name = `audio-${id}`;
        const ball = new THREE.Mesh(
          new THREE.SphereGeometry(1.4, 20, 14),
          new THREE.MeshStandardMaterial({ color: "#78c9b5", emissive: "#2c7a68", roughness: 0.4 }),
        );
        const ring = new THREE.Mesh(
          new THREE.TorusGeometry(2.6, 0.16, 8, 40),
          new THREE.MeshBasicMaterial({ color: "#78c9b5" }),
        );
        ring.rotation.x = Math.PI / 2;
        marker.add(ball, ring);
        marker.userData.entityId = id;
        this.audioRoot.add(marker);
        source = { marker, sound: null, key };
        this.audioSources.set(id, source);
        if (this.listener) void this.attachSound(source, sha, audio);
      }
      const node = this.nodes.get(id);
      if (node) {
        const box = new THREE.Box3().setFromObject(node.container);
        if (!box.isEmpty()) {
          const center = box.getCenter(new THREE.Vector3());
          source.marker.position.set(center.x, this.mode === "play" ? center.y : box.max.y + 2.5, center.z);
        }
      }
    }
  }

  private async attachSound(source: AudioSource, sha: string, audio: AudioComponent) {
    const listener = this.listener;
    if (!listener) return;
    let buffer = this.audioBuffers.get(sha);
    if (!buffer) {
      buffer = this.fetchBlob(sha).then((data) => listener.context.decodeAudioData(data));
      this.audioBuffers.set(sha, buffer);
    }
    try {
      const decoded = await buffer;
      if (!this.listener || this.audioSources.get(source.marker.userData.entityId as string) !== source) return;
      const sound = new THREE.PositionalAudio(this.listener);
      sound.setBuffer(decoded);
      sound.setLoop(audio.loop !== false);
      sound.setVolume(audio.gain ?? 1);
      sound.setRefDistance(Math.max(1, (audio.radius_m ?? 20) / 5));
      sound.setMaxDistance(audio.radius_m ?? 20);
      source.marker.add(sound);
      source.sound = sound;
      if (!this.mutedAudio.has(source.marker.userData.entityId as string)) sound.play();
    } catch (error) {
      this.audioBuffers.delete(sha);
      this.callbacks.onError?.(`Son ${sha.slice(0, 10)} illisible : ${String(error)}`);
    }
  }

  private removeAudio(id: string, source: AudioSource) {
    if (source.sound) {
      if (source.sound.isPlaying) source.sound.stop();
      source.sound.disconnect();
    }
    source.marker.removeFromParent();
    source.marker.traverse((object) => {
      const mesh = object as THREE.Mesh;
      if (mesh.isMesh) {
        mesh.geometry.dispose();
        (mesh.material as THREE.Material).dispose();
      }
    });
    this.audioSources.delete(id);
  }

  /** Must be called from a user gesture (browser autoplay policy). */
  setAudioEnabled(enabled: boolean) {
    if (enabled && !this.listener) {
      this.listener = new THREE.AudioListener();
      this.camera.add(this.listener);
      void this.listener.context.resume();
      for (const [id, source] of [...this.audioSources]) this.removeAudio(id, source);
      if (this.lastSnapshot) this.syncAudio(this.lastSnapshot);
    } else if (!enabled && this.listener) {
      for (const source of this.audioSources.values()) {
        if (source.sound) {
          if (source.sound.isPlaying) source.sound.stop();
          source.sound.disconnect();
          source.sound.removeFromParent();
          source.sound = null;
        }
      }
      this.camera.remove(this.listener);
      void this.listener.context.suspend();
      this.listener = null;
    }
    this.dirty = true;
  }

  audioSourceCount(): number {
    return this.audioSources.size;
  }

  private frameAll() {
    if (!this.controls) return;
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
    if (!this.controls) return;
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

  /** Point the camera (capture / QA views) and draw one frame now. */
  setView(position: number[], target: number[], fov: number) {
    this.camera.position.fromArray(position);
    this.camera.fov = fov;
    this.camera.updateProjectionMatrix();
    this.camera.lookAt(new THREE.Vector3().fromArray(target));
    this.renderNow();
  }

  /**
   * Compile every shader and upload every texture now (all LOD levels
   * included), so the first frames of a walk do not stall on GPU uploads.
   */
  async warmUp(): Promise<void> {
    const lods: THREE.LOD[] = [];
    this.root.traverse((o) => {
      if ((o as THREE.LOD).isLOD) lods.push(o as THREE.LOD);
    });
    for (const lod of lods) for (const level of lod.levels) level.object.visible = true;
    const textures = new Set<THREE.Texture>();
    this.scene.traverse((o) => {
      const mesh = o as THREE.Mesh;
      if (!mesh.isMesh) return;
      for (const m of Array.isArray(mesh.material) ? mesh.material : [mesh.material]) {
        for (const value of Object.values(m)) if ((value as THREE.Texture)?.isTexture) textures.add(value as THREE.Texture);
      }
    });
    for (const texture of textures) this.renderer.initTexture(texture);
    await this.renderer.compileAsync(this.scene, this.camera);
    this.renderer.render(this.scene, this.camera);
    for (const lod of lods) lod.update(this.camera);
    this.dirty = true;
  }

  renderNow() {
    this.renderer.render(this.scene, this.camera);
    this.dirty = false;
  }

  get missingMaterials(): string[] {
    return [...this.pool.missingMaterials].sort();
  }

  get gl(): WebGLRenderingContext | WebGL2RenderingContext {
    return this.renderer.getContext();
  }

  stats() {
    const info = this.renderer.info;
    return {
      entities: this.nodes.size,
      drawCalls: info.render.calls,
      triangles: info.render.triangles,
      geometries: info.memory.geometries,
      audioSources: this.audioSources.size,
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
    this.controls?.removeEventListener("change", this.invalidate);
    this.setAudioEnabled(false);
    for (const [id, source] of [...this.audioSources]) this.removeAudio(id, source);
    for (const [id, node] of [...this.nodes]) this.removeNode(id, node);
    this.pool.disposeAll();
    this.skyTexture?.dispose();
    this.controls?.dispose();
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }
}
