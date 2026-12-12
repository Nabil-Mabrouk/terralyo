// Play-mode input: keyboard/mouse + Gamepad API, polled once per frame.
// - actions, not device codes: move/look axes, interact, cancel, pickup,
//   jump, sprint, pause;
// - radial deadzone (default 0.15, configurable), diagonal normalised;
// - remapping of keys and gamepad buttons, persisted in localStorage;
// - the gamepad layout is never assumed: `mapping !== "standard"` is surfaced.

export type ButtonAction = "interact" | "cancel" | "pickup" | "jump" | "sprint" | "pause";
export const BUTTON_ACTIONS: ButtonAction[] = ["interact", "pickup", "jump", "sprint", "cancel", "pause"];

export const ACTION_LABEL: Record<ButtonAction, string> = {
  interact: "Interagir", pickup: "Ramasser", jump: "Sauter", sprint: "Courir",
  cancel: "Annuler", pause: "Pause",
};

export interface InputSettings {
  version: 1;
  deadzone: number;
  lookSensitivity: number; // radians per pixel (mouse)
  stickLookSpeed: number; // radians per second at full deflection
  invertY: boolean;
  keys: Record<ButtonAction, string[]>; // KeyboardEvent.code
  move: { forward: string[]; back: string[]; left: string[]; right: string[] };
  pad: Record<ButtonAction, number[]>; // Gamepad button indices
}

export const DEFAULT_SETTINGS: InputSettings = {
  version: 1,
  deadzone: 0.15,
  lookSensitivity: 0.0022,
  stickLookSpeed: 2.6,
  invertY: false,
  keys: {
    interact: ["KeyE"], pickup: ["KeyF"], jump: ["Space"], sprint: ["ShiftLeft", "ShiftRight"],
    cancel: ["Backspace"], pause: ["KeyP"],
  },
  move: { forward: ["KeyW", "ArrowUp"], back: ["KeyS", "ArrowDown"], left: ["KeyA", "ArrowLeft"], right: ["KeyD", "ArrowRight"] },
  // Standard mapping: 0 A, 1 B, 2 X, 3 Y, 7 right trigger, 9 start.
  pad: { interact: [0], cancel: [1], pickup: [2], jump: [3], sprint: [7], pause: [9] },
};

const STORAGE_KEY = "wf-input-v1";

export function loadSettings(storage: Pick<Storage, "getItem"> | null = safeStorage()): InputSettings {
  try {
    const raw = storage?.getItem(STORAGE_KEY);
    if (!raw) return structuredClone(DEFAULT_SETTINGS);
    const parsed = JSON.parse(raw) as Partial<InputSettings>;
    if (parsed.version !== 1) return structuredClone(DEFAULT_SETTINGS);
    return {
      ...structuredClone(DEFAULT_SETTINGS), ...parsed,
      keys: { ...DEFAULT_SETTINGS.keys, ...parsed.keys },
      move: { ...DEFAULT_SETTINGS.move, ...parsed.move },
      pad: { ...DEFAULT_SETTINGS.pad, ...parsed.pad },
      deadzone: clamp(Number(parsed.deadzone ?? DEFAULT_SETTINGS.deadzone), 0, 0.6),
    };
  } catch {
    return structuredClone(DEFAULT_SETTINGS);
  }
}

export function saveSettings(settings: InputSettings, storage: Pick<Storage, "setItem"> | null = safeStorage()) {
  try {
    storage?.setItem(STORAGE_KEY, JSON.stringify(settings));
  } catch {
    // private mode / quota: settings stay in memory
  }
}

function safeStorage(): Storage | null {
  try {
    return typeof window !== "undefined" ? window.localStorage : null;
  } catch {
    return null;
  }
}

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

/** Radial deadzone with rescaling: no drift inside, full range outside. */
export function applyDeadzone(x: number, y: number, deadzone: number): [number, number] {
  const magnitude = Math.hypot(x, y);
  if (magnitude <= deadzone || magnitude === 0) return [0, 0];
  const scaled = Math.min(1, (magnitude - deadzone) / (1 - deadzone));
  return [(x / magnitude) * scaled, (y / magnitude) * scaled];
}

/** Keyboard diagonals must not be faster than straight lines. */
export function normaliseMove(x: number, y: number): [number, number] {
  const magnitude = Math.hypot(x, y);
  return magnitude > 1 ? [x / magnitude, y / magnitude] : [x, y];
}

/** Snapshot of one frame of input (all devices merged). */
export interface FrameInput {
  moveX: number; // +right
  moveY: number; // +forward
  lookX: number; // radians this frame (+ = turn right)
  lookY: number; // radians this frame (+ = look up)
  held: Record<ButtonAction, boolean>;
  pressed: Record<ButtonAction, boolean>; // rising edge this frame
  device: "keyboard" | "gamepad";
}

export interface GamepadInfo {
  id: string;
  mapping: string; // "standard" or "" (unknown layout)
  index: number;
}

type PadLike = Pick<Gamepad, "id" | "mapping" | "index" | "axes" | "buttons" | "connected">;

const noButtons = (): Record<ButtonAction, boolean> => ({
  interact: false, cancel: false, pickup: false, jump: false, sprint: false, pause: false,
});

export class InputController {
  private keys = new Set<string>();
  // Keys pressed since the last poll: a tap shorter than one frame still counts.
  private tapped = new Set<string>();
  private mouseDx = 0;
  private mouseDy = 0;
  private previous = noButtons();
  private lastDevice: "keyboard" | "gamepad" = "keyboard";
  private capture: ((code: { key?: string; button?: number }) => void) | null = null;
  gamepad: GamepadInfo | null = null;

  constructor(
    public settings: InputSettings,
    private getPads: () => (PadLike | null)[] = () =>
      (typeof navigator !== "undefined" && navigator.getGamepads ? [...navigator.getGamepads()] : []),
  ) {}

  attach(target: Window) {
    target.addEventListener("keydown", this.onKeyDown);
    target.addEventListener("keyup", this.onKeyUp);
    target.addEventListener("blur", this.onBlur);
  }

  detach(target: Window) {
    target.removeEventListener("keydown", this.onKeyDown);
    target.removeEventListener("keyup", this.onKeyUp);
    target.removeEventListener("blur", this.onBlur);
  }

  /** Remapping: the next key or pad button is reported once. */
  captureNext(callback: (code: { key?: string; button?: number }) => void) {
    this.capture = callback;
  }

  private onKeyDown = (event: KeyboardEvent) => {
    if (this.capture) {
      const capture = this.capture;
      this.capture = null;
      event.preventDefault();
      capture({ key: event.code });
      return;
    }
    if (isTyping(event)) return;
    this.keys.add(event.code);
    if (!event.repeat) this.tapped.add(event.code);
    this.lastDevice = "keyboard";
    if (event.code === "Space" || event.code.startsWith("Arrow")) event.preventDefault();
  };

  private onKeyUp = (event: KeyboardEvent) => {
    this.keys.delete(event.code);
  };

  private onBlur = () => {
    this.keys.clear(); // focus lost: no stuck key
  };

  addMouse(dx: number, dy: number) {
    this.mouseDx += dx;
    this.mouseDy += dy;
    this.lastDevice = "keyboard";
  }

  /** Inject a key state (tests, on-screen controls). */
  setKey(code: string, down: boolean) {
    if (down) {
      this.keys.add(code);
      this.tapped.add(code);
    }
    else this.keys.delete(code);
  }

  private keyDown(codes: string[]) {
    return codes.some((c) => this.keys.has(c));
  }

  private keyTapped(codes: string[]) {
    return codes.some((c) => this.tapped.has(c));
  }

  poll(dt: number): FrameInput {
    const s = this.settings;
    let moveX = (this.keyDown(s.move.right) ? 1 : 0) - (this.keyDown(s.move.left) ? 1 : 0);
    let moveY = (this.keyDown(s.move.forward) ? 1 : 0) - (this.keyDown(s.move.back) ? 1 : 0);
    [moveX, moveY] = normaliseMove(moveX, moveY);
    let lookX = this.mouseDx * s.lookSensitivity;
    let lookY = -this.mouseDy * s.lookSensitivity;
    this.mouseDx = 0;
    this.mouseDy = 0;
    const held = noButtons();
    const tapped = noButtons();
    for (const action of BUTTON_ACTIONS) {
      held[action] = this.keyDown(s.keys[action]);
      tapped[action] = this.keyTapped(s.keys[action]);
    }
    this.tapped.clear();

    const pad = this.getPads().find((p) => p && p.connected) ?? null;
    this.gamepad = pad ? { id: pad.id, mapping: pad.mapping, index: pad.index } : null;
    if (pad) {
      if (this.capture) {
        const pressedIndex = pad.buttons.findIndex((b) => b.pressed);
        if (pressedIndex >= 0) {
          const capture = this.capture;
          this.capture = null;
          capture({ button: pressedIndex });
        }
      }
      const [mx, my] = applyDeadzone(pad.axes[0] ?? 0, pad.axes[1] ?? 0, s.deadzone);
      const [lx, ly] = applyDeadzone(pad.axes[2] ?? 0, pad.axes[3] ?? 0, s.deadzone);
      if (mx || my || lx || ly) this.lastDevice = "gamepad";
      moveX = clamp(moveX + mx, -1, 1);
      moveY = clamp(moveY - my, -1, 1); // stick up = negative axis
      [moveX, moveY] = normaliseMove(moveX, moveY);
      lookX += lx * s.stickLookSpeed * dt;
      lookY += -ly * s.stickLookSpeed * dt;
      for (const action of BUTTON_ACTIONS) {
        const down = s.pad[action].some((i) => pad.buttons[i]?.pressed);
        if (down) this.lastDevice = "gamepad";
        held[action] = held[action] || down;
      }
    }
    if (s.invertY) lookY = -lookY;
    const pressed = noButtons();
    for (const action of BUTTON_ACTIONS) {
      pressed[action] = (held[action] && !this.previous[action]) || tapped[action];
    }
    this.previous = held;
    return { moveX, moveY, lookX, lookY, held, pressed, device: this.lastDevice };
  }
}

function isTyping(event: KeyboardEvent): boolean {
  const target = event.target as HTMLElement | null;
  return !!target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable);
}

const KEY_NAMES: Record<string, string> = {
  Space: "Espace", ShiftLeft: "Maj", ShiftRight: "Maj droite", Backspace: "Retour", Escape: "Échap",
  ArrowUp: "↑", ArrowDown: "↓", ArrowLeft: "←", ArrowRight: "→", Enter: "Entrée",
};

export function keyLabel(code: string): string {
  if (KEY_NAMES[code]) return KEY_NAMES[code];
  if (code.startsWith("Key")) return code.slice(3);
  if (code.startsWith("Digit")) return code.slice(5);
  return code;
}

const STANDARD_BUTTONS = ["A", "B", "X", "Y", "LB", "RB", "LT", "RT", "Select", "Start", "L3", "R3",
  "↑", "↓", "←", "→", "Home"];

export function buttonLabel(index: number, mapping: string | undefined): string {
  return mapping === "standard" && STANDARD_BUTTONS[index] ? STANDARD_BUTTONS[index] : `Bouton ${index}`;
}
