import { expect, test } from "@playwright/test";
import { evidenceDir, login, PASSWORD, useProxy } from "./support";

// M6 follow-up: a square is centred on its own geometry (BD TOPO named way and
// roundabout ring), not on the BAN "street" point lying on the roadway, and the
// radius proposed holds it (up to 200 m). Real IGN services: opt-in with
// E2E_GEO_LIVE=1. Public places only. Screenshots: evidence/M6/.

useProxy();
const EVIDENCE = evidenceDir("M6");
test.skip(process.env.E2E_GEO_LIVE !== "1", "réseau IGN : E2E_GEO_LIVE=1");

test("a square is centred on its geometry with a radius that holds it", async ({ page }) => {
  test.setTimeout(300_000);
  expect(PASSWORD, "E2E_ADMIN_PASSWORD must be set").not.toBe("");
  await login(page);
  await page.goto("/studio");
  await page.getByRole("tab", { name: "Lieu réel (adresse)" }).click();

  await page.getByLabel("Adresse en France métropolitaine").fill("Place Charles de Gaulle, Paris");
  await page.getByRole("button", { name: "Chercher" }).click();
  const candidate = page.locator(".wf-candidate", { hasText: "Place Charles de Gaulle 75116" }).first();
  await expect(candidate).toContainText("Centre de la place d'après sa géométrie BD TOPO et son rond-point");
  await candidate.locator("input").check();
  await expect(page.locator(".wf-radius")).toContainText("m proposés pour cette place");
  await expect(page.getByTestId("wf-place-style").getByLabel(/Stylisé/)).toBeChecked();
  await page.screenshot({ path: `${EVIDENCE}/square-chosen.png` });
  await page.getByRole("button", { name: "Construire ce lieu" }).click();
  await page.waitForURL(/\/studio\/[0-9a-f-]{36}$/);

  await expect(page.getByTestId("wf-run-status")).toContainText("Terminé", { timeout: 240_000 });
  await expect(page.getByTestId("wf-viewport")).toHaveAttribute("data-entity-count", /^[1-9][0-9]+$/);
  await page.waitForTimeout(3000);
  await page.screenshot({ path: `${EVIDENCE}/etoile-live.png` });
  await page.locator(".wf-tree button", { hasText: "Relief réel" }).click();
  await expect(page.getByTestId("wf-inspector")).toContainText("stylisé (tracé mesuré");

  // Street level: facades from the Blender kit, LiDAR trees, stylised ground.
  await page.getByTestId("wf-play-button").click();
  const play = page.getByTestId("wf-play");
  await expect(play).toHaveAttribute("data-phase", "ready", { timeout: 60_000 });
  await page.getByTestId("wf-play-start").click();
  await expect(play).toHaveAttribute("data-phase", "playing");
  await page.waitForTimeout(2500);
  await page.screenshot({ path: `${EVIDENCE}/etoile-street.png` });
});
