// Play mode orchestration: stable snapshot -> scene (play mode) -> Rapier ->
// first-person controller, contextual interactions, spatial audio, pause.
// No React state per frame: the HUD is pushed at ~5 Hz and test probes are
// written to data-* attributes of the host element.

import * as THREE from "three";
import type { Snapshot } from "../protocol/types";
import { InputController, type FrameInput, type GamepadInfo, type InputSettings } from "./input";
import { EYE_HEIGHT, PlayPhysics } from "./playPhysics";
import {
  initialState, interactionOf, migrateState, spawnOf, type Interaction, type PlayState,
} from "./playSave";
import { SceneRuntime } from "./sceneRuntime";

export interface PlayHud {
  revisionId: string | null;
  prompt: string | null;
  target: string | null;
  inventory: string[];
  paused: boolean;
  pointerLocked: boolean;
  device: "keyboard" | "gamepad";
  gamepad: GamepadInfo | null;
  grounded: boolean;
  message: string | null;
  fps: number;
}

export interface LoadResult {
  notes: string[];
  respawned: boolean;
}

const PITCH_LIMIT = (85 * Math.PI) / 180;
const DEG = Math.PI / 180;

export class PlayRuntime {
  readonly scene: SceneRuntime;
  readonly input: InputController;
  private physics: PlayPhysics | null = null;
  private snapshot: Snapshot | null = null;
  private state: PlayState | null = null;
  private yaw = 0;
  private pitch = 0;
  private paused = true;
  private target: { entityId: string; interaction: Interaction } | null = null;
  private message: { text: string; until: number } | null = null;
  private lastHud = 0;
  private frames = 0;
  private fpsWindowStart = 0;
  private fps = 0;
  private lastInput: FrameInput | null = null;
  private disposed = false;

  constructor(
    private host: HTMLElement,
    fetchBlob: (sha: string, signal?: AbortSignal) => Promise<ArrayBuffer>,
    private onHud: (hud: PlayHud) => void,
    settings: InputSettings,
    private onPauseRequest: () => void = () => undefined,
  ) {
    this.scene = new SceneRuntime(host, fetchBlob, {}, false, "play");
    this.input = new InputController(settings);
    this.input.attach(window);
    document.addEventListener("pointerlockchange", this.onLockChange);
    this.scene.canvas.addEventListener("mousemove", this.onMouseMove);
    window.addEventListener("keydown", this.onKeyDown);
    // The continuous loop starts once a world is loaded: rendering every
    // frame before that only competes with the loads (software GL).
  }

  get revisionId(): string | null {
    return this.snapshot?.revision_id ?? null;
  }

  /** Build scene + physics for a stable snapshot and place the player. */
  async load(snapshot: Snapshot, saved: PlayState | null): Promise<LoadResult> {
    const spawn = spawnOf(snapshot);
    if (!spawn) throw new Error("Aucun point d'apparition unique : cette version n'est pas jouable.");
    await this.scene.reconcile(snapshot);
    if (this.disposed) return { notes: [], respawned: false };
    const physics = await PlayPhysics.create(this.physicsSource(snapshot), spawn.bounds, spawn.position);
    if (!physics.isFree(spawn.position)) {
      const blocker = physics.blockerAt(spawn.position);
      physics.dispose();
      throw new Error(`Point d'apparition obstrué (${blocker ?? "?"}) : version refusée.`);
    }
    const migration = saved
      ? migrateState(saved, snapshot, (p) => physics.isFree(p))
      : { state: initialState(snapshot), notes: [], respawned: false };
    this.physics?.dispose();
    this.physics = physics;
    this.snapshot = snapshot;
    this.buildDoorFrames(snapshot);
    this.applyState(migration.state);
    this.scene.setFrameHook(this.frame);
    this.pushHud(true);
    return { notes: migration.notes, respawned: migration.respawned };
  }

  /**
   * Adopt a newer stable revision while paused: swap scene and physics, migrate
   * the current state. If the new version is not playable here, put the
   * previous one back (scene reconciled again from the asset cache).
   */
  async adopt(next: Snapshot): Promise<LoadResult & { ok: boolean; reason?: string }> {
    if (!this.paused) throw new Error("Adoption uniquement en pause.");
    const previous = this.snapshot;
    const current = this.currentState();
    try {
      const result = await this.load(next, current);
      return { ok: true, ...result };
    } catch (error) {
      if (previous) await this.load(previous, current);
      return { ok: false, notes: [], respawned: false, reason: String((error as Error).message ?? error) };
    }
  }

  private physicsSource(snapshot: Snapshot) {
    return {
      snapshot,
      container: (id: string) => this.scene.entityContainer(id),
      mesh: (id: string) => this.scene.entityMesh(id),
    };
  }

  private applyState(state: PlayState) {
    const snapshot = this.snapshot!;
    this.state = structuredClone(state);
    for (const entity of snapshot.entities) {
      const interaction = interactionOf(entity);
      const flags = this.state.entities[entity.entity_id] ?? {};
      if (interaction?.kind === "door") this.physics?.setDoor(entity.entity_id, Boolean(flags.open), true);
      if (interaction?.kind === "pickup") this.scene.setEntityVisible(entity.entity_id, !flags.taken);
      if (interaction?.kind === "toggle_audio") this.scene.setEntityAudio(entity.entity_id, flags.audio_on !== false);
    }
    const p = this.state.player;
    this.physics?.place(p.position_m);
    this.yaw = p.yaw_deg * DEG;
    this.pitch = Math.max(-PITCH_LIMIT, Math.min(PITCH_LIMIT, p.pitch_deg * DEG));
    this.updateCamera();
  }

  currentState(): PlayState | null {
    if (!this.state || !this.physics) return null;
    const feet = this.physics.feet().map((v) => Math.round(v * 1000) / 1000) as [number, number, number];
    return {
      ...structuredClone(this.state),
      player: {
        position_m: feet,
        yaw_deg: Math.round((this.yaw / DEG) * 100) / 100,
        pitch_deg: Math.round((this.pitch / DEG) * 100) / 100,
      },
    };
  }

  // ------------------------------------------------------------ pause / lock

  requestLock() {
    const canvas = this.scene.canvas as HTMLCanvasElement & { requestPointerLock: () => Promise<void> | void };
    try {
      const result = canvas.requestPointerLock();
      if (result && typeof (result as Promise<void>).catch === "function") {
        (result as Promise<void>).catch(() => this.say("Pointeur non verrouillé : glissez la souris pour regarder."));
      }
    } catch {
      this.say("Pointeur non verrouillé : glissez la souris pour regarder.");
    }
  }

  setPaused(paused: boolean) {
    this.paused = paused;
    if (paused && document.pointerLockElement === this.scene.canvas) document.exitPointerLock();
    this.pushHud(true);
  }

  get isPaused() {
    return this.paused;
  }

  private onLockChange = () => {
    // Escape releases the lock (browser): that is a pause.
    if (document.pointerLockElement !== this.scene.canvas && !this.paused) {
      this.paused = true;
      this.onPauseRequest();
    }
    this.pushHud(true);
  };

  private onMouseMove = (event: MouseEvent) => {
    if (this.paused) return;
    if (document.pointerLockElement === this.scene.canvas || event.buttons === 1) {
      this.input.addMouse(event.movementX, event.movementY);
    }
  };

  private onKeyDown = (event: KeyboardEvent) => {
    if (event.code === "Escape" && !this.paused) {
      this.setPaused(true); // also releases the pointer lock (menus need the cursor)
      this.onPauseRequest();
    }
  };

  setSound(enabled: boolean) {
    this.scene.setAudioEnabled(enabled);
    if (enabled && this.state && this.snapshot) {
      for (const [id, flags] of Object.entries(this.state.entities)) {
        if ("audio_on" in flags) this.scene.setEntityAudio(id, flags.audio_on !== false);
      }
    }
  }

  // ------------------------------------------------------------------ frame

  private frame = (dt: number): boolean => {
    const now = performance.now();
    this.frames += 1;
    if (now - this.fpsWindowStart >= 1000) {
      this.fps = Math.round((this.frames * 1000) / Math.max(1, now - this.fpsWindowStart));
      this.frames = 0;
      this.fpsWindowStart = now;
    }
    const input = this.input.poll(dt);
    this.lastInput = input;
    if (input.pressed.pause) {
      this.setPaused(!this.paused);
      if (this.paused) this.onPauseRequest();
    }
    if (!this.physics || this.paused) {
      this.throttledHud(now);
      return false;
    }
    this.yaw -= input.lookX;
    this.pitch = Math.max(-PITCH_LIMIT, Math.min(PITCH_LIMIT, this.pitch + input.lookY));
    this.physics.update(dt, {
      moveX: input.moveX, moveY: input.moveY, yaw: this.yaw,
      sprint: input.held.sprint, jump: input.pressed.jump,
    });
    if (this.state) this.state.play_time_s += dt;
    this.updateCamera();
    this.updateTarget();
    if (input.pressed.interact && this.target) this.interact(this.target.entityId, this.target.interaction);
    else if (input.pressed.pickup && this.target?.interaction.kind === "pickup") {
      this.interact(this.target.entityId, this.target.interaction);
    } else if (input.pressed.cancel) this.message = null;
    this.throttledHud(now);
    return true;
  };

  private updateCamera() {
    if (!this.physics) return;
    const [x, y, z] = this.physics.feet();
    this.scene.camera.position.set(x, y + EYE_HEIGHT, z);
    this.scene.camera.rotation.set(this.pitch, this.yaw, 0, "YXZ");
  }

  private updateTarget() {
    const camera = this.scene.camera;
    const direction = new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion);
    const hit = this.scene.raycastEntity(camera.position.clone(), direction, 4);
    this.target = null;
    if (!this.snapshot) return;
    if (hit) {
      const entity = this.snapshot.entities.find((e) => e.entity_id === hit.entityId);
      const interaction = entity ? interactionOf(entity) : null;
      if (interaction && hit.distance <= (interaction.range_m ?? 2.5)) {
        this.target = { entityId: hit.entityId, interaction };
        return;
      }
    }
    // An open door is also targeted through its frame (its closed pose): the
    // natural gesture to close it, once the leaf has swung away.
    const ray = new THREE.Ray(camera.position.clone(), direction);
    for (const frame of this.doorFrames) {
      const local = ray.clone().applyMatrix4(frame.inverse);
      const point = local.intersectBox(frame.box, new THREE.Vector3());
      if (!point) continue;
      const distance = point.applyMatrix4(frame.matrix).distanceTo(camera.position);
      if (distance <= frame.range && (!hit || distance <= hit.distance + 0.05)) {
        this.target = { entityId: frame.entityId, interaction: frame.interaction };
        return;
      }
    }
  }

  private doorFrames: {
    entityId: string; interaction: Interaction; box: THREE.Box3; matrix: THREE.Matrix4;
    inverse: THREE.Matrix4; range: number;
  }[] = [];

  /** Closed-pose boxes of root-level doors, from the canonical transform. */
  private buildDoorFrames(snapshot: Snapshot) {
    this.doorFrames = [];
    for (const entity of snapshot.entities) {
      const interaction = interactionOf(entity);
      const collision = (entity.components as { collision?: { center?: number[]; size?: number[] } }).collision;
      if (interaction?.kind !== "door" || entity.parent_id !== null || !collision?.center || !collision.size) continue;
      const t = entity.transform;
      const matrix = new THREE.Matrix4().compose(
        new THREE.Vector3().fromArray(t.position_m),
        new THREE.Quaternion().setFromEuler(new THREE.Euler(t.rotation_deg[0] * DEG, t.rotation_deg[1] * DEG, t.rotation_deg[2] * DEG, "XYZ")),
        new THREE.Vector3().fromArray(t.scale),
      );
      const center = new THREE.Vector3().fromArray(collision.center);
      const half = new THREE.Vector3().fromArray(collision.size).multiplyScalar(0.5);
      this.doorFrames.push({
        entityId: entity.entity_id, interaction, matrix, inverse: matrix.clone().invert(),
        box: new THREE.Box3(center.clone().sub(half), center.clone().add(half)),
        range: interaction.range_m ?? 2.5,
      });
    }
  }

  /** Perform an interaction by stable entity id (also used by tests). */
  interact(entityId: string, interaction: Interaction) {
    if (!this.state) return;
    const flags = (this.state.entities[entityId] ??= {});
    const position = new THREE.Vector3();
    this.scene.entityContainer(entityId)?.getWorldPosition(position);
    if (interaction.kind === "door") {
      flags.open = !flags.open;
      this.physics?.setDoor(entityId, flags.open);
      this.scene.playFeedback(position, "door");
      this.say(flags.open ? "Porte ouverte" : "Porte fermée");
    } else if (interaction.kind === "pickup") {
      if (flags.taken) return;
      flags.taken = true;
      if (interaction.item && !this.state.inventory.includes(interaction.item)) this.state.inventory.push(interaction.item);
      this.scene.setEntityVisible(entityId, false);
      this.scene.playFeedback(position, "pickup");
      this.say(`${interaction.item ?? "Objet"} ajouté à l'inventaire`);
    } else if (interaction.kind === "toggle_audio") {
      flags.audio_on = flags.audio_on === false;
      this.scene.setEntityAudio(entityId, flags.audio_on);
      this.scene.playFeedback(position, "toggle");
      this.say(flags.audio_on ? "Fontaine relancée" : "Fontaine coupée");
    }
    this.pushHud(true);
  }

  private say(text: string) {
    this.message = { text, until: performance.now() + 2500 };
  }

  private promptFor(): string | null {
    if (!this.target || !this.state) return null;
    const { entityId, interaction } = this.target;
    const flags = this.state.entities[entityId] ?? {};
    const keys = this.input.settings.keys.interact[0] ?? "KeyE";
    const key = keys.startsWith("Key") ? keys.slice(3) : keys;
    const pad = this.input.gamepad ? " / A" : "";
    switch (interaction.kind) {
      case "door":
        return `${key}${pad} : ${flags.open ? interaction.prompt_close ?? "Fermer" : interaction.prompt_open ?? "Ouvrir"}`;
      case "pickup":
        return `${key}${pad} : ${interaction.prompt ?? "Prendre"}`;
      case "toggle_audio":
        return `${key}${pad} : ${flags.audio_on === false ? interaction.prompt_on ?? "Activer" : interaction.prompt_off ?? "Couper"}`;
      default:
        return null;
    }
  }

  private throttledHud(now: number) {
    if (now - this.lastHud >= 200) this.pushHud(false);
  }

  private pushHud(force: boolean) {
    const now = performance.now();
    if (!force && now - this.lastHud < 200) return;
    this.lastHud = now;
    if (this.message && now > this.message.until) this.message = null;
    const feet = this.physics?.feet() ?? [0, 0, 0];
    const d = this.host.dataset;
    d.player = feet.map((v) => v.toFixed(2)).join(",");
    d.yaw = (this.yaw / DEG).toFixed(1);
    d.grounded = String(this.physics?.grounded ?? false);
    d.paused = String(this.paused);
    d.revision = this.snapshot?.revision_id ?? "";
    d.inventory = (this.state?.inventory ?? []).join(",");
    d.entities = JSON.stringify(this.state?.entities ?? {});
    d.target = this.target?.entityId ?? "";
    d.colliders = String(this.physics?.colliderCount ?? 0);
    d.respawns = String(this.physics?.respawns ?? 0);
    d.audioContext = this.scene.audioContextState;
    d.gamepad = this.input.gamepad ? `${this.input.gamepad.id}|${this.input.gamepad.mapping}` : "";
    d.device = this.lastInput?.device ?? "keyboard";
    this.onHud({
      revisionId: this.snapshot?.revision_id ?? null,
      prompt: this.promptFor(),
      target: this.target?.entityId ?? null,
      inventory: [...(this.state?.inventory ?? [])],
      paused: this.paused,
      pointerLocked: document.pointerLockElement === this.scene.canvas,
      device: this.lastInput?.device ?? "keyboard",
      gamepad: this.input.gamepad,
      grounded: this.physics?.grounded ?? false,
      message: this.message?.text ?? null,
      fps: this.fps,
    });
  }

  // ------------------------------------------------------------- test probes

  /** Development-only probe (exposed on window in dev builds). */
  debug() {
    return {
      state: () => this.currentState(),
      teleport: (x: number, y: number, z: number, yawDeg: number, pitchDeg = 0) => {
        this.physics?.place([x, y, z]);
        this.yaw = yawDeg * DEG;
        this.pitch = pitchDeg * DEG;
        this.updateCamera();
        this.pushHud(true);
      },
      isFree: (x: number, y: number, z: number) => this.physics?.isFree([x, y, z]) ?? false,
      audioPlaying: (entityId: string) => this.scene.audioPlaying(entityId),
      setKey: (code: string, down: boolean) => this.input.setKey(code, down),
    };
  }

  dispose() {
    this.disposed = true;
    this.input.detach(window);
    document.removeEventListener("pointerlockchange", this.onLockChange);
    window.removeEventListener("keydown", this.onKeyDown);
    this.scene.canvas.removeEventListener("mousemove", this.onMouseMove);
    if (document.pointerLockElement === this.scene.canvas) document.exitPointerLock();
    this.physics?.dispose();
    this.physics = null;
    this.scene.setFrameHook(null);
    this.scene.dispose();
  }
}
