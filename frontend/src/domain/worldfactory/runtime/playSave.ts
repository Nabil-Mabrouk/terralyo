// Play state and its migration between stable revisions.
// A save references entities by stable entity_id and remembers the stable
// revision it was taken on. Adopting a newer stable (at pause) or loading an
// old save runs `migrateState`: flags survive only on entities that still
// exist with the same interaction kind, inventory items only if the world
// still defines them, and the player goes back to the spawn when the saved
// position is out of bounds or no longer free (wall moved, building grew...).

import type { SceneEntity, Snapshot } from "../protocol/types";

export interface EntityFlags {
  open?: boolean;
  taken?: boolean;
  audio_on?: boolean;
}

export interface PlayState {
  player: { position_m: [number, number, number]; yaw_deg: number; pitch_deg: number };
  entities: Record<string, EntityFlags>;
  inventory: string[];
  play_time_s: number;
}

export interface Interaction {
  kind: "door" | "pickup" | "toggle_audio";
  item?: string;
  prompt?: string;
  prompt_open?: string;
  prompt_close?: string;
  prompt_on?: string;
  prompt_off?: string;
  open_deg?: number;
  range_m?: number;
}

export interface Bounds {
  min: [number, number, number];
  max: [number, number, number];
}

const FLAG_FOR: Record<Interaction["kind"], keyof EntityFlags> = {
  door: "open", pickup: "taken", toggle_audio: "audio_on",
};

export function interactionOf(entity: SceneEntity): Interaction | null {
  const interaction = (entity.components as { interaction?: Interaction }).interaction;
  return interaction && interaction.kind in FLAG_FOR ? interaction : null;
}

export interface SpawnInfo {
  position: [number, number, number];
  yaw_deg: number;
  bounds: Bounds;
}

export function spawnOf(snapshot: Snapshot): SpawnInfo | null {
  const spawns = snapshot.entities.filter((e) => "spawn" in e.components);
  if (spawns.length !== 1) return null;
  const spawn = spawns[0];
  const components = spawn.components as {
    spawn: { yaw_deg?: number };
    play?: { bounds_m?: Bounds };
  };
  return {
    position: [...spawn.transform.position_m] as [number, number, number],
    yaw_deg: components.spawn.yaw_deg ?? 0,
    bounds: components.play?.bounds_m ?? { min: [-50, -20, -50], max: [50, 60, 50] },
  };
}

/** Initial flags of a stable snapshot (canonical `initial_state`). */
export function initialState(snapshot: Snapshot): PlayState {
  const spawn = spawnOf(snapshot);
  const entities: Record<string, EntityFlags> = {};
  for (const entity of snapshot.entities) {
    const interaction = interactionOf(entity);
    if (!interaction) continue;
    const flag = FLAG_FOR[interaction.kind];
    const initial = (entity.initial_state as EntityFlags)[flag];
    entities[entity.entity_id] = { [flag]: initial ?? (flag === "audio_on") };
  }
  return {
    player: {
      position_m: spawn ? spawn.position : [0, 0, 0],
      yaw_deg: spawn?.yaw_deg ?? 0,
      pitch_deg: 0,
    },
    entities,
    inventory: [],
    play_time_s: 0,
  };
}

export interface Migration {
  state: PlayState;
  notes: string[];
  respawned: boolean;
}

const inside = (p: number[], b: Bounds) => p.every((v, i) => v >= b.min[i] && v <= b.max[i]);

/**
 * Migrate `saved` onto `snapshot`. `isFree(position)` tells whether the
 * player capsule fits at that position in the new physics world.
 */
export function migrateState(
  saved: PlayState,
  snapshot: Snapshot,
  isFree: (position: [number, number, number]) => boolean,
): Migration {
  const base = initialState(snapshot);
  const notes: string[] = [];
  const byId = new Map(snapshot.entities.map((e) => [e.entity_id, e]));
  const items = new Map<string, string>(); // item -> pickup entity id
  for (const entity of snapshot.entities) {
    const interaction = interactionOf(entity);
    if (interaction?.kind === "pickup" && interaction.item) items.set(interaction.item, entity.entity_id);
  }

  const entities = { ...base.entities };
  for (const [id, flags] of Object.entries(saved.entities ?? {})) {
    const entity = byId.get(id);
    const interaction = entity ? interactionOf(entity) : null;
    if (!interaction) {
      notes.push(`${id} n'existe plus ou n'est plus interactif : état ignoré`);
      continue;
    }
    const flag = FLAG_FOR[interaction.kind];
    if (typeof flags[flag] !== "boolean") {
      notes.push(`${id} a changé de type d'interaction : état réinitialisé`);
      continue;
    }
    entities[id] = { [flag]: flags[flag] };
  }

  const inventory: string[] = [];
  for (const item of saved.inventory ?? []) {
    const source = items.get(item);
    if (!source) {
      notes.push(`objet « ${item} » absent de cette version : retiré de l'inventaire`);
      continue;
    }
    if (!inventory.includes(item)) inventory.push(item);
    entities[source] = { taken: true }; // picked up = no longer in the world
  }
  // A pickup marked taken without the item in inventory goes back in the world.
  for (const [item, source] of items) {
    if (entities[source]?.taken && !inventory.includes(item)) entities[source] = { taken: false };
  }

  const spawn = spawnOf(snapshot);
  let player = saved.player;
  let respawned = false;
  const position = player?.position_m;
  const valid = Array.isArray(position) && position.length === 3 && position.every(Number.isFinite);
  if (!valid || !spawn || !inside(position, spawn.bounds) || !isFree(position)) {
    player = base.player;
    respawned = true;
    notes.push("position sauvegardée invalide dans cette version : retour au point d'apparition");
  }
  return {
    state: {
      player: { ...player, position_m: [...player.position_m] as [number, number, number] },
      entities,
      inventory,
      play_time_s: Number.isFinite(saved.play_time_s) ? saved.play_time_s : 0,
    },
    notes,
    respawned,
  };
}
