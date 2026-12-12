import { describe, expect, it } from "vitest";
import type { SceneEntity, Snapshot } from "../protocol/types";
import {
  DEFAULT_SETTINGS, InputController, applyDeadzone, loadSettings, normaliseMove,
} from "./input";
import { initialState, migrateState, spawnOf, type PlayState } from "./playSave";

function entity(id: string, components: Record<string, unknown>, initial: Record<string, unknown> = {},
  position: [number, number, number] = [0, 0, 0]): SceneEntity {
  return {
    entity_id: id, parent_id: null, asset_ref: "x@1.0.0",
    transform: { position_m: position, rotation_deg: [0, 0, 0], scale: [1, 1, 1] },
    overrides: {}, components, initial_state: initial, chunk_id: "central",
  } as SceneEntity;
}

function world(entities: SceneEntity[], revision = "r2"): Snapshot {
  return {
    schema_version: 1, world_id: "w", branch_id: "b", revision_id: revision,
    stable_revision_id: revision, event_watermark: 0, entities,
    environment: {}, assets: { "x@1.0.0": { sha256: "0".repeat(64), size_bytes: 1, media_type: "model/gltf-binary" } },
    playable: true, provenance: {},
  } as unknown as Snapshot;
}

const BOUNDS = { min: [-50, -20, -50], max: [50, 60, 50] };
const spawn = entity("spawn-point", { spawn: { yaw_deg: 0 }, play: { hidden: true, bounds_m: BOUNDS } }, {}, [0, 0, 38]);
const door = entity("cafe-door", { interaction: { kind: "door", open_deg: 90 } }, { open: false });
const lantern = entity("cafe-lantern", { interaction: { kind: "pickup", item: "lanterne" } }, { taken: false });
const fountain = entity("square-fountain", { interaction: { kind: "toggle_audio" }, audio: {} }, { audio_on: true });

const saved: PlayState = {
  player: { position_m: [30, 0, 0], yaw_deg: 90, pitch_deg: -10 },
  entities: { "cafe-door": { open: true }, "cafe-lantern": { taken: true }, "square-fountain": { audio_on: false } },
  inventory: ["lanterne"],
  play_time_s: 42,
};

describe("input", () => {
  it("applies a radial deadzone without drift and rescales to full range", () => {
    expect(applyDeadzone(0.1, 0.1, 0.15)).toEqual([0, 0]);
    expect(applyDeadzone(0.14, 0, 0.15)).toEqual([0, 0]);
    const [x, y] = applyDeadzone(1, 0, 0.15);
    expect(x).toBeCloseTo(1);
    expect(y).toBe(0);
    const [hx] = applyDeadzone(0.575, 0, 0.15);
    expect(hx).toBeCloseTo(0.5);
  });

  it("normalises keyboard diagonals", () => {
    const [x, y] = normaliseMove(1, 1);
    expect(Math.hypot(x, y)).toBeCloseTo(1);
    expect(normaliseMove(0.5, 0)).toEqual([0.5, 0]);
  });

  it("merges keyboard and a standard gamepad, with rising edges and remapping", () => {
    const pad = {
      id: "Test pad", mapping: "standard" as GamepadMappingType, index: 0, connected: true,
      axes: [0.05, 0.08, 0, 0],
      buttons: Array.from({ length: 17 }, () => ({ pressed: false, touched: false, value: 0 })),
    };
    const input = new InputController(structuredClone(DEFAULT_SETTINGS), () => [pad as unknown as Gamepad]);
    let frame = input.poll(1 / 60);
    expect([frame.moveX, frame.moveY]).toEqual([0, 0]); // resting drift is inside the deadzone
    expect(frame.device).toBe("keyboard");
    pad.axes = [0, -1, 0, 0];
    frame = input.poll(1 / 60);
    expect(frame.moveY).toBeCloseTo(1); // stick up = forward
    expect(frame.device).toBe("gamepad");
    pad.buttons[0].pressed = true;
    frame = input.poll(1 / 60);
    expect(frame.pressed.interact).toBe(true);
    frame = input.poll(1 / 60);
    expect(frame.held.interact).toBe(true);
    expect(frame.pressed.interact).toBe(false); // held, not pressed again

    input.settings.pad.interact = [5];
    frame = input.poll(1 / 60);
    expect(frame.held.interact).toBe(false);
    pad.buttons[5].pressed = true;
    expect(input.poll(1 / 60).pressed.interact).toBe(true);
    expect(input.gamepad?.mapping).toBe("standard");

    input.setKey("KeyD", true);
    input.setKey("KeyW", true);
    pad.axes = [0, 0, 0, 0];
    frame = input.poll(1 / 60);
    expect(Math.hypot(frame.moveX, frame.moveY)).toBeCloseTo(1);
  });

  it("counts a key tapped and released between two frames", () => {
    const input = new InputController(structuredClone(DEFAULT_SETTINGS), () => []);
    input.setKey("KeyE", true);
    input.setKey("KeyE", false); // released before the next poll (low frame rate)
    expect(input.poll(0.2).pressed.interact).toBe(true);
    expect(input.poll(0.2).pressed.interact).toBe(false);
  });

  it("falls back to defaults on unreadable stored settings", () => {
    expect(loadSettings({ getItem: () => "{oops" }).deadzone).toBe(0.15);
    expect(loadSettings({ getItem: () => JSON.stringify({ version: 1, deadzone: 9 }) }).deadzone).toBe(0.6);
  });
});

describe("play save migration", () => {
  it("builds the initial state from canonical initial_state and the spawn", () => {
    const snapshot = world([spawn, door, lantern, fountain]);
    expect(spawnOf(snapshot)?.position).toEqual([0, 0, 38]);
    const state = initialState(snapshot);
    expect(state.entities).toEqual({
      "cafe-door": { open: false }, "cafe-lantern": { taken: false }, "square-fountain": { audio_on: true },
    });
    expect(state.player.position_m).toEqual([0, 0, 38]);
  });

  it("keeps everything on an equivalent revision", () => {
    const result = migrateState(saved, world([spawn, door, lantern, fountain]), () => true);
    expect(result.notes).toEqual([]);
    expect(result.respawned).toBe(false);
    expect(result.state.entities["cafe-door"]).toEqual({ open: true });
    expect(result.state.inventory).toEqual(["lanterne"]);
    expect(result.state.player.position_m).toEqual([30, 0, 0]);
  });

  it("drops states of removed entities and items, respawns on a blocked position", () => {
    const result = migrateState(saved, world([spawn, door, fountain]), () => false);
    expect(result.state.inventory).toEqual([]);
    expect(result.state.entities["cafe-lantern"]).toBeUndefined();
    expect(result.state.entities["cafe-door"]).toEqual({ open: true });
    expect(result.respawned).toBe(true);
    expect(result.state.player.position_m).toEqual([0, 0, 38]);
    expect(result.notes.join(" ")).toMatch(/lanterne/);
    expect(result.notes.join(" ")).toMatch(/point d'apparition/);
  });

  it("resets a flag when the interaction kind changed and respawns out of bounds", () => {
    const changed = entity("cafe-door", { interaction: { kind: "pickup", item: "porte" } }, { taken: false });
    const result = migrateState(
      { ...saved, player: { ...saved.player, position_m: [500, 0, 0] } },
      world([spawn, changed, lantern, fountain]), () => true);
    expect(result.state.entities["cafe-door"]).toEqual({ taken: false });
    expect(result.respawned).toBe(true);
  });

  it("puts a pickup back if the item is not in the inventory", () => {
    const result = migrateState({ ...saved, inventory: [] }, world([spawn, door, lantern, fountain]), () => true);
    expect(result.state.entities["cafe-lantern"]).toEqual({ taken: false });
  });
});
