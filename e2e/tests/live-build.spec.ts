import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { NetCut } from "./netcut";

// M1 acceptance (AT-01, AT-03, AT-04, part of AT-15) on a real browser,
// real API/SSE, real worker and real GLB blobs. Screenshots are evidence:
// docs/world-factory/development/evidence/M1/.

const API = process.env.E2E_API_URL ?? "http://localhost:8000";
// The browser reaches the API through this proxy (Vite: VITE_API_URL=http://localhost:8010).
const net = new NetCut(Number(process.env.E2E_PROXY_PORT ?? 8010), Number(new URL(API).port || 80));
test.beforeAll(async () => net.start());
test.afterAll(async () => net.stop());
const EMAIL = process.env.E2E_ADMIN_EMAIL ?? "admin@terralyo-e2e.dev";
const PASSWORD = process.env.E2E_ADMIN_PASSWORD ?? "";
const EVIDENCE = path.resolve(path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1")), "../../docs/world-factory/development/evidence/M1");
fs.mkdirSync(EVIDENCE, { recursive: true });

async function apiToken(request: APIRequestContext): Promise<string> {
  const response = await request.post(`${API}/api/auth/login`, { data: { email: EMAIL, password: PASSWORD } });
  expect(response.ok()).toBeTruthy();
  return ((await response.json()) as { access_token: string }).access_token;
}

async function login(page: Page) {
  await page.goto("/login");
  await page.locator('input[type="email"]').fill(EMAIL);
  await page.locator('input[type="password"]').fill(PASSWORD);
  await page.locator("form button").click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"));
}

async function workHead(request: APIRequestContext, token: string, worldId: string) {
  const world = await (await request.get(`${API}/api/wf/v1/worlds/${worldId}`, {
    headers: { Authorization: `Bearer ${token}` } })).json();
  return world.branch as { branch_id: string; work_head: string; active_run_id: string | null };
}

test("live build: create, watch real revisions, replay history, back to live", async ({ page, request }) => {
  expect(PASSWORD, "E2E_ADMIN_PASSWORD must be set").not.toBe("");
  const token = await apiToken(request);
  await login(page);
  await page.goto("/studio");
  await page.getByLabel("Décris un monde").fill("Village de pêcheurs méditerranéen au coucher du soleil");
  await page.getByRole("button", { name: "Créer" }).click();
  await page.waitForURL(/\/studio\/[0-9a-f-]{36}$/);
  const worldId = page.url().split("/").at(-1)!;

  const viewport = page.getByTestId("wf-viewport");
  await expect(page.getByTestId("wf-run-status")).toContainText("Terminé", { timeout: 60_000 });
  const head = await workHead(request, token, worldId);
  await expect(viewport).toHaveAttribute("data-rendered-revision", head.work_head);
  await expect(viewport).toHaveAttribute("data-entity-count", "12");
  await page.waitForTimeout(1800); // let the change highlight fade for a clean capture
  await page.screenshot({ path: `${EVIDENCE}/live-final.png` });

  // Replay each revision: the viewport shows that exact revision.
  const revisions = (await (await request.get(
    `${API}/api/wf/v1/worlds/${worldId}/branches/${head.branch_id}/revisions`,
    { headers: { Authorization: `Bearer ${token}` } })).json()).items as
    { revision_id: string; ordinal: number; entity_count: number }[];
  for (const ordinal of [1, 2, 3]) {
    const revision = revisions.find((r) => r.ordinal === ordinal)!;
    await page.getByTestId(`wf-rev-${ordinal}`).click();
    await expect(viewport).toHaveAttribute("data-rendered-revision", revision.revision_id);
    await expect(viewport).toHaveAttribute("data-entity-count", String(revision.entity_count));
    await page.waitForTimeout(300);
    await page.screenshot({ path: `${EVIDENCE}/revision-${ordinal}.png` });
  }
  await expect(page.locator(".wf-history-banner")).toContainText("Historique — révision 3");
  await page.getByRole("button", { name: "Retour au direct" }).first().click();
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${EVIDENCE}/revision-4-live.png` });
  await expect(viewport).toHaveAttribute("data-rendered-revision", head.work_head);
  await expect(viewport).toHaveAttribute("data-entity-count", "12");

  // Selection by clicking the tree shows the inspector with the stable ID.
  await page.locator(".wf-tree button", { hasText: "Bâtiment 003" }).click();
  await expect(page.locator(".wf-inspector")).toContainText("building-003");
  await expect(page.locator(".wf-inspector")).toContainText("building-volume-ochre@1.0.0");
});

test("reconnection: offline while the run progresses, resume without gap or resync", async ({ page, request }) => {
  const token = await apiToken(request);
  const auth = { Authorization: `Bearer ${token}` };
  // A run paused before it finishes (the local worker may complete a whole
  // run in under a second: retry until the pause lands first).
  let created: { world_id: string; urls: { run: string } } | null = null;
  for (let attempt = 0; attempt < 8 && !created; attempt++) {
    const candidate = await (await request.post(`${API}/api/wf/v1/worlds`, {
      headers: { ...auth, "Idempotency-Key": `e2e-${Date.now()}-${attempt}` },
      data: { mode: "prompt", prompt: "Reconnexion", seed: 7,
        budget: { mode: "LOCAL_ONLY", currency: "USD", maximum: "0" } },
    })).json();
    const paused = await request.post(`${API}${candidate.urls.run}/commands`,
      { headers: auth, data: { command: "pause" } });
    if (paused.ok()) created = candidate;
    else await expect.poll(async () => (await (await request.get(`${API}${candidate.urls.run}`,
      { headers: auth })).json()).status).toBe("succeeded"); // free the tenant's run slot
  }
  if (!created) throw new Error("could not obtain a paused run");
  await expect.poll(async () => (await (await request.get(`${API}${created!.urls.run}`, { headers: auth })).json()).status)
    .toBe("paused");
  await login(page);
  await page.goto(`/studio/${created.world_id}`);
  const viewport = page.getByTestId("wf-viewport");
  await expect(viewport).toHaveAttribute("data-stream", "open");
  const before = Number(await viewport.getAttribute("data-entity-count"));

  expect(before).toBeLessThan(12);
  net.cut(); // real disconnect: the open SSE stream is destroyed
  await request.post(`${API}${created.urls.run}/commands`, { headers: auth, data: { command: "resume" } });
  await expect.poll(async () => (await (await request.get(`${API}${created.urls.run}`, { headers: auth })).json()).status,
    { timeout: 60_000 }).toBe("succeeded");
  expect(Number(await viewport.getAttribute("data-entity-count"))).toBe(before); // nothing received while cut
  await expect(viewport).not.toHaveAttribute("data-stream", "open");
  net.restore();

  const head = await workHead(request, token, created.world_id);
  await expect(viewport).toHaveAttribute("data-live-revision", head.work_head, { timeout: 45_000 });
  await expect(viewport).toHaveAttribute("data-rendered-revision", head.work_head);
  await expect(viewport).toHaveAttribute("data-entity-count", "12");
  await expect(viewport).toHaveAttribute("data-resync-count", "0"); // resumed by Last-Event-ID
  // Fewer than 12 entities at load means the roofs and facade commits (at
  // least) were produced while disconnected and arrived through the stream.
  expect(await page.locator(".wf-events li", { hasText: "Révision :" }).count()).toBeGreaterThanOrEqual(2);
  await page.screenshot({ path: `${EVIDENCE}/after-reconnect.png` });
});

test("landing page renders with its description and the waitlist", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("h1")).toHaveText("Décrivez un lieu. Regardez-le se construire.");
  await expect(page.locator('meta[name="description"]')).toHaveAttribute("content", /monde 3D explorable/);
  await expect(page.locator("#email-capture")).toBeVisible();

  // Real scroll: the chassis' scroll-driven reveal must bring the FAQ in.
  const faq = page.locator(".faq-accordion > details").last();
  await faq.scrollIntoViewIfNeeded();
  await expect
    .poll(() => faq.evaluate((el) => Number(getComputedStyle(el).opacity)), { timeout: 5_000 })
    .toBeGreaterThan(0.9);
  await page.screenshot({ path: `${EVIDENCE}/landing-scrolled-1440.png` });

  // Full-page captures never scroll, so view() timelines stay at 0: freeze
  // the reveal for these captures only (evidence of content and layout).
  await page.addStyleTag({ content: ".landing *, .landing section { animation: none !important; }" });
  await page.screenshot({ path: `${EVIDENCE}/landing-1440.png`, fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(overflow).toBe(false);
  await page.screenshot({ path: `${EVIDENCE}/landing-390.png`, fullPage: true });
});
