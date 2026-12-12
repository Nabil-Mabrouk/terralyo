// Rapier physics for play mode, built from the STABLE snapshot only.
// - colliders come from each entity's canonical `collision` component
//   (box / boxes / mesh / none), placed with the rendered world matrices;
// - doors are kinematic bodies swung around their hinge;
// - the player is a kinematic capsule moved by Rapier's character controller
//   at a fixed 60 Hz step (gravity, autostep, snap to ground, slopes);
// - invisible walls on the play bounds; falling below them respawns.
// Rapier is loaded lazily (WASM inlined) the first time play mode opens.

import * as THREE from "three";
import type { SceneEntity, Snapshot } from "../protocol/types";
import type { Bounds } from "./playSave";

type RapierModule = typeof import("@dimforge/rapier3d-compat");
type World = InstanceType<RapierModule["World"]>;
type RigidBody = ReturnType<World["createRigidBody"]>;
type Collider = ReturnType<World["createCollider"]>;
type CharacterController = ReturnType<World["createCharacterController"]>;

let rapierPromise: Promise<RapierModule> | null = null;
export function loadRapier(): Promise<RapierModule> {
  rapierPromise ??= import("@dimforge/rapier3d-compat").then(async (module) => {
    const rapier = ((module as unknown as { default?: RapierModule }).default ?? module) as RapierModule;
    await rapier.init();
    return rapier;
  });
  return rapierPromise;
}

// Keep in sync with app/domain/worldfactory/generators/gameplay.py.
export const PLAYER_RADIUS = 0.35;
export const PLAYER_HEIGHT = 1.8;
export const EYE_HEIGHT = 1.65;
const HALF_HEIGHT = PLAYER_HEIGHT / 2 - PLAYER_RADIUS;
export const FIXED_DT = 1 / 60;
// Catch up to 0.25 s of real time per rendered frame: at a few frames per
// second (software GL, weak laptop) the game stays real-time instead of
// slowing down; physics steps on this small world are cheap.
const MAX_STEPS = 15;
const GRAVITY = -9.81;
export const WALK_SPEED = 3.2;
export const SPRINT_SPEED = 5.6;
const JUMP_SPEED = 4.4;
const DOOR_SPEED_DEG = 220;

interface Collision {
  shape: "box" | "boxes" | "mesh" | "none";
  center?: number[];
  size?: number[];
  boxes?: { center: number[]; size: number[] }[];
  body?: "fixed" | "kinematic";
}

export interface PhysicsSource {
  snapshot: Snapshot;
  container: (entityId: string) => THREE.Object3D | undefined;
  mesh: (entityId: string) => THREE.Object3D | null;
}

interface Door {
  body: RigidBody;
  container: THREE.Object3D;
  base: THREE.Quaternion;
  openDeg: number;
  angle: number;
  target: number;
}

export interface StepInput {
  moveX: number; // -1..1, +right
  moveY: number; // -1..1, +forward
  yaw: number; // radians, 0 = facing -Z
  sprint: boolean;
  jump: boolean;
}

export class PlayPhysics {
  private accumulator = 0;
  private verticalSpeed = 0;
  private doors = new Map<string, Door>();
  private colliderEntity = new Map<number, string>();
  grounded = false;
  colliderCount = 0;
  respawns = 0;

  private constructor(
    private rapier: RapierModule,
    private world: World,
    private body: RigidBody,
    private collider: Collider,
    private controller: CharacterController,
    readonly bounds: Bounds,
    private spawn: THREE.Vector3,
  ) {}

  static async create(source: PhysicsSource, bounds: Bounds, spawn: [number, number, number]): Promise<PlayPhysics> {
    const rapier = await loadRapier();
    const world = new rapier.World({ x: 0, y: GRAVITY, z: 0 });
    const fixed = world.createRigidBody(rapier.RigidBodyDesc.fixed());
    const doors = new Map<string, Door>();
    const owners = new Map<number, string>();
    let count = 0;
    for (const entity of source.snapshot.entities) {
      const collision = (entity.components as { collision?: Collision }).collision;
      const container = source.container(entity.entity_id);
      if (!collision || collision.shape === "none" || !container) continue;
      container.updateWorldMatrix(true, false);
      if (collision.body === "kinematic") {
        const door = createDoor(rapier, world, entity, container, collision);
        if (door) {
          doors.set(entity.entity_id, door);
          owners.set(door.body.collider(0).handle, entity.entity_id);
          count += 1;
        }
        continue;
      }
      for (const desc of colliderDescs(rapier, collision, container, source.mesh(entity.entity_id))) {
        const created = world.createCollider(desc, fixed);
        owners.set(created.handle, entity.entity_id);
        count += 1;
      }
    }
    // Invisible walls on the play bounds (x/z), tall enough not to climb over.
    const { min, max } = bounds;
    const height = max[1] - min[1];
    const cy = (max[1] + min[1]) / 2;
    const sx = (max[0] - min[0]) / 2;
    const sz = (max[2] - min[2]) / 2;
    const cx = (max[0] + min[0]) / 2;
    const cz = (max[2] + min[2]) / 2;
    for (const [x, z, hx, hz] of [
      [min[0] - 0.5, cz, 0.5, sz + 1], [max[0] + 0.5, cz, 0.5, sz + 1],
      [cx, min[2] - 0.5, sx + 1, 0.5], [cx, max[2] + 0.5, sx + 1, 0.5],
    ]) {
      world.createCollider(rapier.ColliderDesc.cuboid(hx, height / 2, hz).setTranslation(x, cy, z), fixed);
    }

    const body = world.createRigidBody(
      rapier.RigidBodyDesc.kinematicPositionBased().setTranslation(spawn[0], spawn[1] + PLAYER_HEIGHT / 2 + 0.05, spawn[2]),
    );
    const collider = world.createCollider(rapier.ColliderDesc.capsule(HALF_HEIGHT, PLAYER_RADIUS), body);
    const controller = world.createCharacterController(0.02);
    controller.enableAutostep(0.35, 0.2, false);
    controller.enableSnapToGround(0.3);
    controller.setMaxSlopeClimbAngle((50 * Math.PI) / 180);
    controller.setMinSlopeSlideAngle((60 * Math.PI) / 180);
    controller.setSlideEnabled(true);
    controller.setApplyImpulsesToDynamicBodies(false);
    world.step(); // broad phase ready for the first queries
    const physics = new PlayPhysics(rapier, world, body, collider, controller, bounds,
      new THREE.Vector3(...spawn));
    physics.doors = doors;
    physics.colliderEntity = owners;
    physics.colliderCount = count;
    return physics;
  }

  /** Does the capsule fit with its feet at `feet` (nothing solid overlapping)? */
  isFree(feet: [number, number, number]): boolean {
    const shape = new this.rapier.Capsule(HALF_HEIGHT, PLAYER_RADIUS);
    const center = { x: feet[0], y: feet[1] + PLAYER_HEIGHT / 2 + 0.08, z: feet[2] };
    const hit = this.world.intersectionWithShape(center, { x: 0, y: 0, z: 0, w: 1 }, shape,
      undefined, undefined, this.collider);
    return hit === null;
  }

  /** Entity whose solid collider overlaps the capsule at `feet` (diagnostics). */
  blockerAt(feet: [number, number, number]): string | null {
    const shape = new this.rapier.Capsule(HALF_HEIGHT, PLAYER_RADIUS);
    const center = { x: feet[0], y: feet[1] + PLAYER_HEIGHT / 2 + 0.08, z: feet[2] };
    const hit = this.world.intersectionWithShape(center, { x: 0, y: 0, z: 0, w: 1 }, shape,
      undefined, undefined, this.collider);
    return hit ? this.colliderEntity.get(hit.handle) ?? "limite du monde" : null;
  }

  place(feet: [number, number, number]) {
    this.body.setTranslation({ x: feet[0], y: feet[1] + PLAYER_HEIGHT / 2 + 0.05, z: feet[2] }, true);
    this.verticalSpeed = 0;
    this.world.step();
  }

  feet(): [number, number, number] {
    const t = this.body.translation();
    return [t.x, t.y - PLAYER_HEIGHT / 2, t.z];
  }

  setDoor(entityId: string, open: boolean, instant = false) {
    const door = this.doors.get(entityId);
    if (!door) return;
    door.target = open ? door.openDeg : 0;
    if (instant) {
      door.angle = door.target;
      this.applyDoor(door, true);
    }
  }

  hasDoor(entityId: string) {
    return this.doors.has(entityId);
  }

  private applyDoor(door: Door, teleport = false) {
    const q = door.base.clone().multiply(
      new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), (door.angle * Math.PI) / 180),
    );
    const rotation = { x: q.x, y: q.y, z: q.z, w: q.w };
    if (teleport) door.body.setRotation(rotation, true);
    else door.body.setNextKinematicRotation(rotation);
    door.container.quaternion.copy(q);
  }

  /** Advance by `dt` seconds of real time (fixed sub-steps). */
  update(dt: number, input: StepInput) {
    this.accumulator = Math.min(this.accumulator + dt, FIXED_DT * MAX_STEPS);
    while (this.accumulator >= FIXED_DT) {
      this.fixedStep(input);
      this.accumulator -= FIXED_DT;
      input = { ...input, jump: false }; // a jump press is consumed once
    }
  }

  private fixedStep(input: StepInput) {
    for (const door of this.doors.values()) {
      if (door.angle === door.target) continue;
      const delta = DOOR_SPEED_DEG * FIXED_DT;
      door.angle = Math.abs(door.target - door.angle) <= delta
        ? door.target : door.angle + Math.sign(door.target - door.angle) * delta;
      this.applyDoor(door);
    }
    const speed = input.sprint ? SPRINT_SPEED : WALK_SPEED;
    const sin = Math.sin(input.yaw);
    const cos = Math.cos(input.yaw);
    // forward = (-sin, -cos), right = (cos, -sin) in x/z
    const vx = (-sin * input.moveY + cos * input.moveX) * speed;
    const vz = (-cos * input.moveY - sin * input.moveX) * speed;
    if (this.grounded && input.jump) this.verticalSpeed = JUMP_SPEED;
    this.verticalSpeed = Math.max(this.verticalSpeed + GRAVITY * FIXED_DT, -30);
    const desired = { x: vx * FIXED_DT, y: this.verticalSpeed * FIXED_DT, z: vz * FIXED_DT };
    this.controller.computeColliderMovement(this.collider, desired);
    const move = this.controller.computedMovement();
    this.grounded = this.controller.computedGrounded();
    if (this.grounded && this.verticalSpeed < 0) this.verticalSpeed = 0;
    if (!this.grounded && desired.y > 0 && move.y < desired.y * 0.5) this.verticalSpeed = 0; // head bump
    const t = this.body.translation();
    this.body.setNextKinematicTranslation({ x: t.x + move.x, y: t.y + move.y, z: t.z + move.z });
    this.world.step();
    const feet = this.feet();
    if (feet[1] < this.bounds.min[1]) {
      this.respawns += 1;
      this.place([this.spawn.x, this.spawn.y, this.spawn.z]);
    }
  }

  dispose() {
    this.world.free();
  }
}

function colliderDescs(rapier: RapierModule, collision: Collision, container: THREE.Object3D,
  mesh: THREE.Object3D | null) {
  const descs: ReturnType<RapierModule["ColliderDesc"]["cuboid"]>[] = [];
  const position = new THREE.Vector3();
  const quaternion = new THREE.Quaternion();
  const scale = new THREE.Vector3();
  container.matrixWorld.decompose(position, quaternion, scale);
  const boxes = collision.shape === "box" && collision.center && collision.size
    ? [{ center: collision.center, size: collision.size }]
    : collision.shape === "boxes" ? collision.boxes ?? [] : [];
  for (const box of boxes) {
    const center = new THREE.Vector3().fromArray(box.center).applyMatrix4(container.matrixWorld);
    const half = new THREE.Vector3().fromArray(box.size).multiply(scale).multiplyScalar(0.5);
    descs.push(rapier.ColliderDesc.cuboid(Math.abs(half.x), Math.abs(half.y), Math.abs(half.z))
      .setTranslation(center.x, center.y, center.z)
      .setRotation({ x: quaternion.x, y: quaternion.y, z: quaternion.z, w: quaternion.w }));
  }
  if (collision.shape === "mesh" && mesh) {
    mesh.updateWorldMatrix(true, true);
    mesh.traverse((object) => {
      const m = object as THREE.Mesh;
      if (!m.isMesh) return;
      const geometry = m.geometry as THREE.BufferGeometry;
      const positions = geometry.getAttribute("position");
      if (!positions) return;
      const vertices = new Float32Array(positions.count * 3);
      const v = new THREE.Vector3();
      for (let i = 0; i < positions.count; i += 1) {
        v.fromBufferAttribute(positions, i).applyMatrix4(m.matrixWorld);
        vertices.set([v.x, v.y, v.z], i * 3);
      }
      const index = geometry.getIndex();
      const indices = index ? Uint32Array.from(index.array as ArrayLike<number>)
        : Uint32Array.from({ length: positions.count }, (_, i) => i);
      const desc = rapier.ColliderDesc.trimesh(vertices, indices);
      if (desc) descs.push(desc);
    });
  }
  return descs;
}

function createDoor(rapier: RapierModule, world: World, entity: SceneEntity, container: THREE.Object3D,
  collision: Collision): Door | null {
  if (!collision.center || !collision.size) return null;
  // Closed pose from the CANONICAL transform: the container may still carry a
  // runtime swing from a previous physics world (adoption, reload).
  const [rx, ry, rz] = entity.transform.rotation_deg.map((d) => (d * Math.PI) / 180);
  container.quaternion.setFromEuler(new THREE.Euler(rx, ry, rz, "XYZ"));
  container.updateWorldMatrix(true, false);
  const position = new THREE.Vector3();
  const quaternion = new THREE.Quaternion();
  const scale = new THREE.Vector3();
  container.matrixWorld.decompose(position, quaternion, scale);
  const body = world.createRigidBody(
    rapier.RigidBodyDesc.kinematicPositionBased()
      .setTranslation(position.x, position.y, position.z)
      .setRotation({ x: quaternion.x, y: quaternion.y, z: quaternion.z, w: quaternion.w }),
  );
  const c = new THREE.Vector3().fromArray(collision.center).multiply(scale);
  const half = new THREE.Vector3().fromArray(collision.size).multiply(scale).multiplyScalar(0.5);
  world.createCollider(
    rapier.ColliderDesc.cuboid(Math.abs(half.x), Math.abs(half.y), Math.abs(half.z)).setTranslation(c.x, c.y, c.z),
    body,
  );
  const interaction = (entity.components as { interaction?: { open_deg?: number } }).interaction;
  return {
    body, container, base: container.quaternion.clone(),
    openDeg: interaction?.open_deg ?? 90, angle: 0, target: 0,
  };
}
