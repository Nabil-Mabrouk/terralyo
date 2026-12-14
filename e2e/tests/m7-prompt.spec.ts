import { expect, test } from "@playwright/test";
import { evidenceDir, login, PASSWORD, useProxy } from "./support";

// M7 (D034, AT-01): a prompt becomes a validated brief, the approved village
// generator builds what the brief says, and what it cannot build is listed.
// Local interpreter: no model call, no cost. The paid path (llm-proxy) is
// covered offline by tests/domain/test_m7.py and checked on the server.

useProxy();
const EVIDENCE = evidenceDir("M7");

test("prompt -> brief -> world, unsupported requests listed", async ({ page }) => {
  expect(PASSWORD, "E2E_ADMIN_PASSWORD must be set").not.toBe("");
  await login(page);
  await page.goto("/studio");
  await page.getByLabel("Décris un monde").fill(
    "Sept immeubles de cinq étages aux toits plats, en brique et gris, au coucher du soleil, près d'un port");
  await expect(page.getByLabel("Interprétation du prompt")).toHaveValue("__local__");
  await page.screenshot({ path: `${EVIDENCE}/prompt-local.png` });
  await page.getByRole("button", { name: "Créer" }).click();
  await page.waitForURL(/\/studio\/[0-9a-f-]{36}$/);

  await expect(page.getByTestId("wf-run-status")).toContainText("Terminé", { timeout: 120_000 });
  const brief = page.getByTestId("wf-brief");
  await expect(brief).toContainText("7 bâtiments de 5 étage(s)");
  await expect(brief).toContainText("interprète local (gratuit)");
  await expect(page.getByTestId("wf-unsupported")).toContainText("port");
  const tree = page.locator(".wf-tree button", { hasText: "Bâtiment" });
  await expect(tree).toHaveCount(7);
  await page.waitForTimeout(2000);
  await page.screenshot({ path: `${EVIDENCE}/brief-world.png` });
});
