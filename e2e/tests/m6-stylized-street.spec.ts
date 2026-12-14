import { expect, test } from "@playwright/test";
import { evidenceDir, login, PASSWORD, useProxy } from "./support";

// Stylised render of a real place, seen from the street: measured buildings
// dressed with the Blender facade kit (windows, shutters, shopfronts, cornices),
// roofs in the game palette, LiDAR HD trees. Real IGN services: opt-in with
// E2E_GEO_LIVE=1. Public places only. Screenshots: evidence/M6/.

useProxy();
const EVIDENCE = evidenceDir("M6");
test.skip(process.env.E2E_GEO_LIVE !== "1", "réseau IGN : E2E_GEO_LIVE=1");

test("a real place in the stylised render, from the street", async ({ page }) => {
  test.setTimeout(300_000);
  expect(PASSWORD, "E2E_ADMIN_PASSWORD must be set").not.toBe("");
  await login(page);
  await page.goto("/studio");
  await page.getByRole("tab", { name: "Lieu réel (adresse)" }).click();
  await page.getByLabel("Adresse en France métropolitaine").fill("Place du Capitole, Toulouse");
  await page.getByRole("button", { name: "Chercher" }).click();
  const candidate = page.locator(".wf-candidate", { hasText: "Place du Capitole" }).first();
  await candidate.locator("input").check();
  await expect(page.getByTestId("wf-place-style").getByLabel(/Stylisé/)).toBeChecked();
  await page.getByRole("button", { name: "Construire ce lieu" }).click();
  await page.waitForURL(/\/studio\/[0-9a-f-]{36}$/);
  await expect(page.getByTestId("wf-run-status")).toContainText("Terminé", { timeout: 240_000 });
  await page.waitForTimeout(3000);
  await page.screenshot({ path: `${EVIDENCE}/capitole-stylized.png` });

  // A dressed building says what is measured and what is the game's.
  await page.locator(".wf-tree button", { hasText: "Bâtiment" }).first().click();
  const provenance = page.getByTestId("wf-provenance");
  await expect(provenance).toContainText("kit Blender");

  await page.getByTestId("wf-play-button").click();
  const play = page.getByTestId("wf-play");
  await expect(play).toHaveAttribute("data-phase", "ready", { timeout: 60_000 });
  await page.getByTestId("wf-play-start").click();
  await expect(play).toHaveAttribute("data-phase", "playing");
  await page.waitForTimeout(2500);
  await page.screenshot({ path: `${EVIDENCE}/capitole-street.png` });
});
