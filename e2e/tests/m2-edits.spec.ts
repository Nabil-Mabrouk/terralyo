import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { API, apiToken, evidenceDir, login, useProxy, workHead } from "./support";

// M2 acceptance on a real browser: local material / geometry / audio edits
// through the studio UI with their impact report (AT-07), undo and restore
// as new commits, fork into a new world, and the shared library (AT-06).
// Screenshots: docs/world-factory/development/evidence/M2/.

useProxy();
const EVIDENCE = evidenceDir("M2");

async function settledHead(request: APIRequestContext, token: string, worldId: string, previous: string) {
  let head = await workHead(request, token, worldId);
  await expect.poll(async () => {
    head = await workHead(request, token, worldId);
    return head.active_run_id === null && head.work_head !== previous;
  }, { timeout: 60_000 }).toBe(true);
  return head.work_head;
}

async function applyEdit(page: Page, entityLabel: string, prompt: string) {
  await page.locator(".wf-tree button", { hasText: entityLabel }).click();
  await page.locator("#wf-edit-prompt").fill(prompt);
  await page.getByRole("button", { name: "Appliquer" }).click();
  await expect(page.locator(".wf-edit [role=status]")).toContainText("Retouche planifiée");
}

test("local edits with visible impact, undo, restore and fork", async ({ page, request }) => {
  const token = await apiToken(request);
  const auth = { Authorization: `Bearer ${token}` };
  const created = await (await request.post(`${API}/api/wf/v1/worlds`, {
    headers: { ...auth, "Idempotency-Key": crypto.randomUUID() },
    data: { mode: "prompt", prompt: "Port de pêche, retouches locales M2", seed: 42,
      budget: { mode: "LOCAL_ONLY", currency: "USD", maximum: "0" } },
  })).json();
  const worldId = created.world_id as string;
  let head = await settledHead(request, token, worldId, "");

  await login(page);
  await page.goto(`/studio/${worldId}`);
  const viewport = page.getByTestId("wf-viewport");
  const impact = page.getByTestId("wf-impact");
  await expect(viewport).toHaveAttribute("data-rendered-revision", head);
  await page.waitForTimeout(1800);
  await page.screenshot({ path: `${EVIDENCE}/before-edits.png` });

  // 1. Material: one entity override, geometry/collision/nav hashes unchanged.
  await applyEdit(page, "Bâtiment 002", "Enduit bleu");
  head = await settledHead(request, token, worldId, head);
  await expect(viewport).toHaveAttribute("data-rendered-revision", head);
  await expect(impact).toContainText("Retouche de Bâtiment 002 : teinte bleu");
  await expect(page.getByTestId("wf-impact-unchanged")).toContainText("maillage, collision, navigation, son");
  await expect(page.getByTestId("wf-inspector")).toContainText("surcharge locale");
  await impact.scrollIntoViewIfNeeded(); // the click on "Appliquer" scrolled the panel
  await page.waitForTimeout(1800);
  await page.screenshot({ path: `${EVIDENCE}/edit-material.png` });

  // 2. Geometry: two storeys, the roof follows, navigation footprint unchanged.
  await applyEdit(page, "Bâtiment 001", "ajoute deux étages");
  head = await settledHead(request, token, worldId, head);
  await expect(viewport).toHaveAttribute("data-rendered-revision", head);
  await expect(impact).toContainText("roof-001");
  await expect(page.getByTestId("wf-impact-unchanged")).toContainText("navigation");
  await expect(page.getByTestId("wf-impact-unchanged")).not.toContainText("collision");
  await impact.scrollIntoViewIfNeeded(); // the click on "Appliquer" scrolled the panel
  await page.waitForTimeout(1800);
  await page.screenshot({ path: `${EVIDENCE}/edit-geometry.png` });

  // 3. Audio: a synthesised loop, no mesh work; a marker appears in the scene.
  await applyEdit(page, "Bâtiment 004", "Ajoute un son de fontaine");
  head = await settledHead(request, token, worldId, head);
  await expect(viewport).toHaveAttribute("data-rendered-revision", head);
  await expect(page.getByTestId("wf-impact-unchanged")).toContainText("maillage, collision, navigation, matériaux");
  await expect(viewport).toHaveAttribute("data-audio-sources", "2"); // + the square fountain (M4)
  await page.getByRole("button", { name: "Activer le son" }).click();
  await expect(page.getByRole("button", { name: "Son activé" })).toBeVisible();
  await impact.scrollIntoViewIfNeeded(); // the click on "Appliquer" scrolled the panel
  await page.waitForTimeout(1800);
  await page.screenshot({ path: `${EVIDENCE}/edit-audio.png` });

  // 4. A request outside the local vocabulary is refused, never guessed.
  await page.locator(".wf-tree button", { hasText: "Bâtiment 003" }).click();
  await page.locator("#wf-edit-prompt").fill("fais quelque chose de joli");
  await page.getByRole("button", { name: "Appliquer" }).click();
  await expect(page.locator(".wf-edit-error")).toContainText("non comprise");
  await expect(page.locator(".wf-edit-error li")).toHaveCount(5);
  await page.screenshot({ path: `${EVIDENCE}/edit-refused.png` });

  // 5. Undo = a new commit restoring the previous content.
  await page.getByRole("button", { name: "Annuler cette retouche" }).click();
  head = await settledHead(request, token, worldId, head);
  await expect(viewport).toHaveAttribute("data-rendered-revision", head);
  await expect(impact).toContainText("Dernier retour arrière");
  await expect(viewport).toHaveAttribute("data-audio-sources", "1");

  // 6. Restore an old version from the timeline (history is kept).
  await page.getByTestId("wf-rev-2").click();
  await expect(page.locator(".wf-history-banner")).toContainText("Historique — révision 2");
  await page.getByRole("button", { name: "Restaurer cette version" }).click();
  head = await settledHead(request, token, worldId, head);
  await expect(viewport).toHaveAttribute("data-rendered-revision", head);
  await expect(viewport).toHaveAttribute("data-entity-count", "7");
  await expect(page.locator(".wf-notice")).toContainText("contenu identique à la cible");
  await expect(page.getByTestId("wf-rev-10")).toBeVisible();
  await page.waitForTimeout(1800);
  await page.screenshot({ path: `${EVIDENCE}/restored-v2.png` });

  // 7. Fork the geometry revision (v7: v0-v5 build, v6 material) into an independent world.
  await page.getByTestId("wf-rev-7").click();
  await page.getByRole("button", { name: "Dupliquer en nouveau monde" }).click();
  await page.waitForURL((url) => url.pathname.startsWith("/studio/") && !url.pathname.endsWith(worldId));
  await expect(viewport).toHaveAttribute("data-entity-count", "17");
  await expect(page.locator(".wf-world-name")).toContainText("copie v7");
  await page.waitForTimeout(1800);
  await page.screenshot({ path: `${EVIDENCE}/fork-of-v7.png` });

  // 8. The library shows shared immutable versions and their reuse.
  await page.goto("/studio");
  const library = page.getByTestId("wf-assets");
  await expect(library).toContainText("ambience-fountain@1.0.0");
  const volumeRow = library.locator("tr", { hasText: "building-volume@1.0.0" });
  await expect(volumeRow).toBeVisible();
  const worlds = Number(await volumeRow.locator("td").nth(3).innerText());
  expect(worlds).toBeGreaterThanOrEqual(2);
  await page.screenshot({ path: `${EVIDENCE}/library.png`, fullPage: true });
});
