import { expect, test } from "@playwright/test";
import { evidenceDir, login, PASSWORD, useProxy } from "./support";

// M6 acceptance (AT-02, real-source part) in a real browser: address search,
// ambiguity, explicit choice, live build from the IGN Géoplateforme, provenance
// in the inspector, attribution. Needs the network (real IGN services): opt-in
// with E2E_GEO_LIVE=1. Public places only. Screenshots: evidence/M6/.

useProxy();
const EVIDENCE = evidenceDir("M6");
test.skip(process.env.E2E_GEO_LIVE !== "1", "réseau IGN : E2E_GEO_LIVE=1");

test("real address: choose the point, watch the place build, read its provenance", async ({ page }) => {
  test.setTimeout(240_000);
  expect(PASSWORD, "E2E_ADMIN_PASSWORD must be set").not.toBe("");
  await login(page);
  await page.goto("/studio");
  await page.getByRole("tab", { name: "Lieu réel (adresse)" }).click();

  // Ambiguous address: several close candidates, nothing chosen for the user.
  await page.getByLabel("Adresse en France métropolitaine").fill("rue de la paix");
  await page.getByRole("button", { name: "Chercher" }).click();
  await expect(page.locator(".wf-candidates legend")).toContainText("plusieurs lieux possibles");
  await expect(page.locator(".wf-candidates .wf-warn")).toContainText("candidats proches");
  await expect(page.getByRole("button", { name: "Construire ce lieu" })).toBeDisabled();
  await page.screenshot({ path: `${EVIDENCE}/address-ambiguous.png` });

  // A precise public place: still an explicit choice.
  await page.getByLabel("Adresse en France métropolitaine").fill("Place du Capitole, Toulouse");
  await page.getByRole("button", { name: "Chercher" }).click();
  const candidate = page.locator(".wf-candidate", { hasText: "Place du Capitole" }).first();
  await expect(candidate).toBeVisible();
  await expect(page.locator(".wf-candidates")).toContainText("Source : IGN");
  await candidate.locator("input").check();
  // The faithful render (aerial photograph); the stylised one is checked in m6-square.
  await page.getByTestId("wf-place-style").getByLabel(/Photo aérienne/).check();
  await page.screenshot({ path: `${EVIDENCE}/address-chosen.png` });
  await page.getByRole("button", { name: "Construire ce lieu" }).click();
  await page.waitForURL(/\/studio\/[0-9a-f-]{36}$/);

  // Live build from the real sources, then stable and playable.
  await expect(page.getByTestId("wf-run-status")).toContainText("Terminé", { timeout: 180_000 });
  const viewport = page.getByTestId("wf-viewport");
  await expect(viewport).toHaveAttribute("data-entity-count", /^[1-9][0-9]+$/);
  const panel = page.getByTestId("wf-real-place");
  await expect(panel).toContainText("IGN — BD TOPO®, mise à jour");
  await expect(panel).toContainText("IGN — RGE ALTI®");
  await expect(panel).toContainText("IGN — BD ORTHO®");
  await expect(panel).toContainText("EPSG:2154");
  await page.waitForTimeout(2000); // let the change highlight fade
  await page.screenshot({ path: `${EVIDENCE}/capitole-live.png` });

  // A real building: measured footprint and height, roof height derived from the
  // measured roof altitudes, window layout marked fictional (D032).
  await page.locator(".wf-tree button", { hasText: "Bâtiment" }).first().click();
  const provenance = page.getByTestId("wf-provenance");
  await expect(provenance).toContainText("Emprise");
  await expect(provenance.locator(".wf-prov-observed").first()).toBeVisible();
  await expect(provenance.locator(".wf-prov-fictional")).toContainText("fictif");
  await expect(provenance).toContainText("BATIMENT");
  await expect(provenance).toContainText("Hauteur de toiture");
  await expect(provenance).toContainText("Matériau des murs");
  await expect(page.getByTestId("wf-inspector")).toContainText("à pans");
  await provenance.scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${EVIDENCE}/capitole-inspector.png` });

  // The relief, with its source and grid.
  await page.locator(".wf-tree button", { hasText: "Relief réel" }).click();
  await expect(page.getByTestId("wf-inspector")).toContainText("dénivelé");
  await expect(provenance).toContainText("RGE ALTI");
  await expect(page.getByTestId("wf-inspector")).toContainText("photo aérienne réelle");
  await expect(provenance).toContainText("Aspect du sol");
  await expect(provenance).toContainText("photographie aérienne BD ORTHO");
});
