import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { API, apiToken, evidenceDir, login, useProxy, workHead } from "./support";

// M4 acceptance (AT-09) on a real browser: Rapier physics on the stable
// revision, keyboard and (synthetic) gamepad, door / pickup / switchable
// spatial sound, pause, save and resume, stable head isolated from previews
// and adopted only at pause. A physical controller is NOT exercised here.
// Screenshots: docs/world-factory/development/evidence/M4/.

useProxy();
const EVIDENCE = evidenceDir("M4");
// Long walks with real timing on software-rendered WebGL: more than the 120 s default.
test.describe.configure({ timeout: 300_000 });

type Probe = {
  teleport: (x: number, y: number, z: number, yawDeg: number, pitchDeg?: number) => void;
  audioPlaying: (entityId: string) => boolean;
};

async function settledWorld(request: APIRequestContext, token: string, seed = 42) {
  const auth = { Authorization: `Bearer ${token}` };
  const created = await (await request.post(`${API}/api/wf/v1/worlds`, {
    headers: { ...auth, "Idempotency-Key": crypto.randomUUID() },
    data: { mode: "prompt", prompt: "Place de village jouable (M4)", seed,
      budget: { mode: "LOCAL_ONLY", currency: "USD", maximum: "0" } },
  })).json();
  const worldId = created.world_id as string;
  await expect.poll(async () => {
    const world = await (await request.get(`${API}/api/wf/v1/worlds/${worldId}`, { headers: auth })).json();
    return world.branch.active_run_id === null && world.branch.stable_head === world.branch.work_head
      && world.branch.stable_head !== null;
  }, { timeout: 90_000 }).toBe(true);
  return { worldId, branch: await workHead(request, token, worldId) };
}

async function snapshot(request: APIRequestContext, token: string, worldId: string, branchId: string) {
  return (await request.get(`${API}/api/wf/v1/worlds/${worldId}/branches/${branchId}/snapshot`,
    { headers: { Authorization: `Bearer ${token}` } })).json();
}

const player = async (page: Page) =>
  (await page.getByTestId("wf-play").getAttribute("data-player"))!.split(",").map(Number);
const flags = async (page: Page) =>
  JSON.parse((await page.getByTestId("wf-play").getAttribute("data-entities")) ?? "{}");

async function teleport(page: Page, x: number, y: number, z: number, yaw: number, pitch = 0) {
  await page.evaluate(([a, b, c, d, e]) => (window as unknown as { __wfPlay: Probe }).__wfPlay.teleport(a, b, c, d, e),
    [x, y, z, yaw, pitch]);
  await page.waitForTimeout(400); // settle on the ground
}

async function hold(page: Page, code: string, ms: number) {
  await page.keyboard.down(code);
  await page.waitForTimeout(ms);
  await page.keyboard.up(code);
  await page.waitForTimeout(250);
}

async function startPlaying(page: Page, worldId: string, button: "wf-play-start" | "wf-play-continue" = "wf-play-start") {
  await page.goto(`/studio/${worldId}`);
  await page.getByTestId("wf-play-button").click();
  const play = page.getByTestId("wf-play");
  await expect(play).toHaveAttribute("data-phase", "ready", { timeout: 30_000 });
  await page.getByTestId(button).click();
  await expect(play).toHaveAttribute("data-phase", "playing");
  await expect(play).toHaveAttribute("data-paused", "false");
  return play;
}

test("play: spawn, walk, wall, door, pickup, spatial sound, pause, save and resume", async ({ page, request }) => {
  const token = await apiToken(request);
  const { worldId, branch } = await settledWorld(request, token);
  const scene = await snapshot(request, token, worldId, branch.branch_id);
  await login(page);
  const play = await startPlaying(page, worldId);
  await expect(play).toHaveAttribute("data-revision", branch.work_head);
  expect(Number(await play.getAttribute("data-colliders"))).toBeGreaterThan(20);

  // Spawn on the road, grounded, not falling through the terrain.
  await expect(play).toHaveAttribute("data-grounded", "true");
  const [sx, sy, sz] = await player(page);
  expect(Math.abs(sx)).toBeLessThan(0.1);
  expect(Math.abs(sz - 38)).toBeLessThan(0.1);
  expect(sy).toBeGreaterThan(-0.05);
  await page.waitForTimeout(1000);
  expect(Math.abs((await player(page))[1] - sy)).toBeLessThan(0.02);
  await page.screenshot({ path: `${EVIDENCE}/spawn.png` });

  // Keyboard walk (W = KeyW, i.e. Z on AZERTY): forward is -Z at yaw 0.
  await hold(page, "KeyW", 1500);
  const [, , wz] = await player(page);
  // 3.2 m/s for ~1.5 s; key down/up land on frame boundaries (a few frames
  // per second under software GL), so the effective hold is up to ~0.7 s longer.
  expect(sz - wz).toBeGreaterThan(3);
  expect(sz - wz).toBeLessThan(3.2 * 2.3);

  // Wall: building-002 east face; walking west for 2 s does not cross it.
  const b2 = scene.entities.find((e: { entity_id: string }) => e.entity_id === "building-002");
  const [bx, , bz] = b2.transform.position_m as number[];
  const face = bx + b2.transform.scale[0] / 2;
  await teleport(page, face + 1.5, 0.2, bz, 90);
  await hold(page, "KeyW", 2000);
  const [cx] = await player(page);
  expect(cx).toBeGreaterThan(face + 0.3);
  expect(cx).toBeLessThan(face + 0.45);
  await page.screenshot({ path: `${EVIDENCE}/wall-collision.png` });

  // Door: closed blocks, E opens, then walk into the café.
  await teleport(page, 25.8, 0.1, 0, -90);
  await expect(play).toHaveAttribute("data-target", "cafe-door");
  await expect(page.getByTestId("wf-play-prompt")).toContainText("Ouvrir la porte");
  await hold(page, "KeyW", 1500);
  expect((await player(page))[0]).toBeLessThan(27.3);
  await page.screenshot({ path: `${EVIDENCE}/door-closed.png` });
  await page.keyboard.press("KeyE");
  await expect.poll(async () => (await flags(page))["cafe-door"]).toEqual({ open: true });
  await page.waitForTimeout(700);
  await page.screenshot({ path: `${EVIDENCE}/door-open.png` });
  await hold(page, "KeyW", 1800);
  expect((await player(page))[0]).toBeGreaterThan(29);
  await page.screenshot({ path: `${EVIDENCE}/inside-cafe.png` });

  // Pickup: the lantern on the table, picked with F (X on a pad).
  await teleport(page, 31.2, 0.1, 0.2, -90, -30);
  await expect(play).toHaveAttribute("data-target", "cafe-lantern");
  await page.keyboard.press("KeyF");
  await expect(page.getByTestId("wf-play-inventory")).toContainText("lanterne");
  await expect(play).toHaveAttribute("data-inventory", "lanterne");
  await expect.poll(async () => (await flags(page))["cafe-lantern"]).toEqual({ taken: true });
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${EVIDENCE}/pickup.png` });

  // Spatial sound: unlocked by the start click; the fountain can be switched.
  await expect(play).toHaveAttribute("data-audio-context", "running");
  const playing = () => page.evaluate(() => (window as unknown as { __wfPlay: Probe }).__wfPlay.audioPlaying("square-fountain"));
  await expect.poll(playing).toBe(true);
  await teleport(page, 26.4, 0.1, 0, 90, -20);
  await expect(play).toHaveAttribute("data-target", "square-fountain");
  await page.keyboard.press("KeyE");
  await expect.poll(playing).toBe(false);
  await page.keyboard.press("KeyE");
  await expect.poll(playing).toBe(true);
  await page.screenshot({ path: `${EVIDENCE}/fountain.png` });

  // Pause (Escape) and save.
  await page.keyboard.press("Escape");
  await expect(play).toHaveAttribute("data-paused", "true");
  const before = await player(page);
  await page.waitForTimeout(500);
  expect(await player(page)).toEqual(before); // physics stopped
  await page.getByTestId("wf-play-save").click();
  await expect(page.getByTestId("wf-play-pause")).toContainText("Partie sauvegardée");
  await page.screenshot({ path: `${EVIDENCE}/pause-saved.png` });
  const saved = await (await request.get(
    `${API}/api/wf/v1/worlds/${worldId}/branches/${branch.branch_id}/play-save`,
    { headers: { Authorization: `Bearer ${token}` } })).json();
  expect(saved.revision_id).toBe(branch.work_head);
  expect(saved.state.inventory).toEqual(["lanterne"]);
  expect(saved.state.entities["cafe-door"]).toEqual({ open: true });

  // Quit, come back, resume the save: same place, door open, lantern kept.
  await page.getByRole("button", { name: "Sauvegarder et quitter" }).click();
  await expect(page.getByTestId("wf-play")).toHaveCount(0);
  await page.getByTestId("wf-play-button").click();
  await expect(page.getByTestId("wf-play")).toHaveAttribute("data-phase", "ready", { timeout: 30_000 });
  await page.getByTestId("wf-play-continue").click();
  const resumed = page.getByTestId("wf-play");
  await expect(resumed).toHaveAttribute("data-inventory", "lanterne");
  const back = await player(page);
  expect(Math.hypot(back[0] - before[0], back[2] - before[2])).toBeLessThan(0.2);
  expect((await flags(page))["cafe-door"]).toEqual({ open: true });
});

test("stable head: previews never reach the game, a new stable is adopted only at pause", async ({ page, request }) => {
  const token = await apiToken(request);
  const auth = { Authorization: `Bearer ${token}` };
  const { worldId, branch } = await settledWorld(request, token, 7);
  const stable1 = branch.work_head;
  const base = `${API}/api/wf/v1/worlds/${worldId}/branches/${branch.branch_id}`;
  await login(page);
  const play = await startPlaying(page, worldId);
  await expect(play).toHaveAttribute("data-revision", stable1);
  await teleport(page, 31.2, 0.1, 0.2, -90, -30);
  await expect(play).toHaveAttribute("data-target", "cafe-lantern");
  await page.keyboard.press("KeyF");
  await expect(play).toHaveAttribute("data-inventory", "lanterne");

  // A preview revision (rollback to the greybox, no café): work head moves,
  // the game keeps running the stable revision, no "new stable" badge.
  const revisions = (await (await request.get(`${base}/revisions`, { headers: auth })).json()).items;
  const greybox = revisions.find((r: { ordinal: number }) => r.ordinal === 4);
  const rollback = await request.post(`${base}/rollback`, {
    headers: { ...auth, "Idempotency-Key": crypto.randomUUID() },
    data: { base_revision: stable1, target_revision: greybox.revision_id } });
  expect(rollback.status()).toBe(201);
  await expect(page.locator(".wf-studio")).toBeAttached();
  await page.waitForTimeout(1500);
  await expect(play).toHaveAttribute("data-revision", stable1);
  await expect(page.getByTestId("wf-play-newer")).toHaveCount(0);
  expect(Object.keys(await flags(page))).toContain("cafe-door"); // still the café world
  await page.screenshot({ path: `${EVIDENCE}/preview-ignored.png` });

  // Make the head playable again: gate passes -> a NEW stable revision.
  const run = await request.post(`${base}/playable`, { headers: { ...auth, "Idempotency-Key": crypto.randomUUID() } });
  expect(run.status()).toBe(202);
  await expect(page.getByTestId("wf-play-newer")).toBeVisible({ timeout: 120_000 });
  const stable2 = (await workHead(request, token, worldId)).work_head;
  expect(stable2).not.toBe(stable1);
  await page.waitForTimeout(800);
  await expect(play).toHaveAttribute("data-revision", stable1); // no hot swap while playing
  await page.screenshot({ path: `${EVIDENCE}/new-stable-badge.png` });

  // Adopt at pause: same state migrated by entity id.
  await page.keyboard.press("Escape");
  await page.getByTestId("wf-play-adopt").click();
  await expect(play).toHaveAttribute("data-revision", stable2);
  await expect(page.getByTestId("wf-play-pause")).toContainText("adoptée");
  await expect(play).toHaveAttribute("data-inventory", "lanterne");
  await expect.poll(async () => (await flags(page))["cafe-lantern"]).toEqual({ taken: true });
  await page.screenshot({ path: `${EVIDENCE}/adopted.png` });
});

test("gamepad (synthetic standard pad): move, interact, remap, pause", async ({ page, request }) => {
  await page.addInitScript(() => {
    const pad = {
      id: "Synthetic test pad (STANDARD GAMEPAD)", mapping: "standard", index: 0, connected: true,
      timestamp: 0, axes: [0, 0, 0, 0],
      buttons: Array.from({ length: 17 }, () => ({ pressed: false, touched: false, value: 0 })),
    };
    (window as unknown as { __pad: typeof pad }).__pad = pad;
    Object.defineProperty(navigator, "getGamepads", { value: () => [pad] });
  });
  const setPad = (axes: number[] | null, button?: [number, boolean]) => page.evaluate(([a, b]) => {
    const pad = (window as unknown as { __pad: { axes: number[]; buttons: { pressed: boolean; value: number }[] } }).__pad;
    if (a) pad.axes = a as number[];
    if (b) {
      const [index, down] = b as [number, boolean];
      pad.buttons[index].pressed = down;
      pad.buttons[index].value = down ? 1 : 0;
    }
  }, [axes, button ?? null] as const);
  const tap = async (index: number) => {
    // Gamepads are polled once per frame (no events): hold across a few frames.
    await setPad(null, [index, true]);
    await page.waitForTimeout(700);
    await setPad(null, [index, false]);
    await page.waitForTimeout(700);
  };

  const token = await apiToken(request);
  const { worldId } = await settledWorld(request, token, 11);
  await login(page);
  const play = await startPlaying(page, worldId);
  await expect(play).toHaveAttribute("data-gamepad", /^Synthetic test pad.*\|standard$/);
  await expect(page.locator(".wf-play-top")).toContainText("Manette : Synthetic test pad");

  // Resting drift inside the 0.15 deadzone: no movement.
  const [, , z0] = await player(page);
  await setPad([0.08, 0.1, 0, 0]);
  await page.waitForTimeout(800);
  expect(Math.abs((await player(page))[2] - z0)).toBeLessThan(0.02);
  // Left stick forward.
  await setPad([0, -1, 0, 0]);
  await page.waitForTimeout(1200);
  await setPad([0, 0, 0, 0]);
  await page.waitForTimeout(200);
  expect(z0 - (await player(page))[2]).toBeGreaterThan(2.5);
  await expect(play).toHaveAttribute("data-device", "gamepad");

  // A opens the door.
  await teleport(page, 25.8, 0.1, 0, -90);
  await expect(play).toHaveAttribute("data-target", "cafe-door");
  await tap(0);
  await expect.poll(async () => (await flags(page))["cafe-door"]).toEqual({ open: true });
  await page.waitForTimeout(600);
  await tap(0); // A again closes it (the leaf swung into the café: aim through the frame again)
  await expect.poll(async () => (await flags(page))["cafe-door"]).toEqual({ open: false });

  // Start = pause; remap "Interagir" to RB (button 5) through the menu.
  await tap(9);
  await expect(play).toHaveAttribute("data-paused", "true");
  await page.getByRole("button", { name: "Contrôles" }).click();
  const row = page.getByTestId("wf-play-controls").locator("tr", { hasText: "Interagir" });
  await row.locator("button").nth(1).click();
  await expect(row).toContainText("Appuyez sur un bouton");
  await tap(5);
  await expect(row.locator("button").nth(1)).toHaveText("RB");
  await page.screenshot({ path: `${EVIDENCE}/gamepad-remap.png` });
  await page.getByRole("button", { name: "Reprendre", exact: true }).click();
  await expect(play).toHaveAttribute("data-paused", "false");
  await teleport(page, 25.8, 0.1, 0, -90);
  await expect(play).toHaveAttribute("data-target", "cafe-door");
  // A no longer interacts: held across several frames, nothing happens.
  await setPad(null, [0, true]);
  await page.waitForTimeout(1500);
  await setPad(null, [0, false]);
  expect((await flags(page))["cafe-door"]).toEqual({ open: false });
  // RB does: held until the door reacts (a pad has no events, only per-frame
  // polling — at 1-3 frames/s a short press can fall between two frames).
  await setPad(null, [5, true]);
  await expect.poll(async () => (await flags(page))["cafe-door"], { timeout: 10_000 }).toEqual({ open: true });
  await setPad(null, [5, false]);
  // Restore defaults for the next runs (settings persist in localStorage).
  await page.evaluate(() => localStorage.removeItem("wf-input-v1"));
});
