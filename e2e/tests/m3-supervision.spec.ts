import { expect, test, type APIRequestContext } from "@playwright/test";
import { API, apiToken, evidenceDir, login, useProxy, workHead } from "./support";

// M3 acceptance on a real browser and the real worker (AT-05, AT-11):
// a silent CPU process stays supervised (heartbeats, template summaries,
// "silent but alive"), cancel kills a running process, and a paid call in
// LOCAL_ONLY is refused before reaching the provider (run blocked, then
// cancelled). Needs the stack started with WF_DIAGNOSTICS=true and short
// cadences (see e2e/README.md). Screenshots: evidence/M3/.

useProxy();
const EVIDENCE = evidenceDir("M3");

type Json = Record<string, unknown>;

async function api(request: APIRequestContext, token: string, method: "GET" | "POST", path: string, data?: Json) {
  const response = await request.fetch(`${API}/api/wf/v1${path}`, {
    method, data, headers: { Authorization: `Bearer ${token}` },
  });
  expect(response.ok(), `${method} ${path}: ${await response.text()}`).toBeTruthy();
  return (await response.json()) as Json;
}

async function runStatus(request: APIRequestContext, token: string, runId: string) {
  return (await api(request, token, "GET", `/runs/${runId}`)).status as string;
}

test("supervised silent worker, cancel, and fail-closed budget", async ({ page, request }) => {
  test.setTimeout(240_000);
  const token = await apiToken(request);
  const created = await (await request.post(`${API}/api/wf/v1/worlds`, {
    headers: { Authorization: `Bearer ${token}`, "Idempotency-Key": crypto.randomUUID() },
    data: { mode: "prompt", prompt: "Quartier test, supervision M3", seed: 7,
      budget: { mode: "LOCAL_ONLY", currency: "USD", maximum: "0" } },
  })).json();
  const worldId = created.world_id as string;
  const branchId = created.branch_id as string;
  await expect.poll(async () => (await workHead(request, token, worldId)).active_run_id,
    { timeout: 60_000 }).toBeNull();
  const diagnostics = `/worlds/${worldId}/branches/${branchId}/diagnostics`;

  await login(page);
  await page.goto(`/studio/${worldId}`);
  const panel = page.getByTestId("wf-run-panel");

  // 1. Silent CPU process: no output, but the supervisor keeps reporting it.
  const silent = (await api(request, token, "POST", diagnostics, { seconds: 25, silent: true })).run_id as string;
  const silentTask = panel.locator("[data-testid=wf-task][data-state=silent]");
  await expect(silentTask).toContainText("worker vivant", { timeout: 60_000 });
  await expect(page.getByTestId("wf-summary")).toContainText("silencieux", { timeout: 30_000 });
  await expect(page.getByTestId("wf-supervisor")).toContainText("dernier signal");
  await page.screenshot({ path: `${EVIDENCE}/silent-worker.png` });
  await expect.poll(() => runStatus(request, token, silent), { timeout: 120_000 }).toBe("succeeded");
  await expect(page.getByTestId("wf-run-status")).toContainText("Terminé");
  await expect(page.getByTestId("wf-costs")).toContainText("1 local(aux), 0 externe(s)");
  await page.screenshot({ path: `${EVIDENCE}/dag-completed.png` });
  const done = await api(request, token, "GET", `/runs/${silent}`);
  const kinds = (done.tasks as Json[]).map((t) => [t.key, t.status]);
  expect(kinds).toEqual([["cpu_a", "succeeded"], ["cpu_b", "succeeded"], ["model", "succeeded"]]);

  // 2. Cancel while the CPU process runs: it is killed, the run ends promptly.
  const longRun = (await api(request, token, "POST", diagnostics, { seconds: 90, silent: false })).run_id as string;
  await expect(panel.locator("[role=progressbar]").first()).toBeVisible({ timeout: 60_000 });
  await page.screenshot({ path: `${EVIDENCE}/cpu-progress.png` });
  const before = Date.now();
  await page.locator(".wf-topbar").getByRole("button", { name: "Annuler" }).click();
  await expect.poll(() => runStatus(request, token, longRun), { timeout: 20_000 }).toBe("cancelled");
  expect(Date.now() - before).toBeLessThan(15_000);
  await expect(page.getByTestId("wf-run-status")).toContainText("Annulé");
  const cancelled = await api(request, token, "GET", `/runs/${longRun}`);
  expect((cancelled.tasks as Json[]).every((t) => t.status === "cancelled")).toBeTruthy();
  await page.screenshot({ path: `${EVIDENCE}/cancelled.png` });

  // 3. LOCAL_ONLY: an external call is refused before the provider is called.
  const paid = (await api(request, token, "POST", diagnostics,
    { seconds: 2, external_call: { mock: "ok" } })).run_id as string;
  await expect(page.getByTestId("wf-blocked")).toContainText("le fournisseur n'a pas été appelé",
    { timeout: 60_000 });
  const costs = await api(request, token, "GET", `/runs/${paid}/costs`);
  expect(costs.computed).toBe("0");
  expect(costs.refused_calls).toBe(1);
  await page.getByTestId("wf-costs").locator("summary").click();
  await page.screenshot({ path: `${EVIDENCE}/local-only-blocked.png` });
  await page.getByRole("button", { name: "Annuler le run" }).click();
  await expect.poll(() => runStatus(request, token, paid), { timeout: 20_000 }).toBe("cancelled");
  expect((await workHead(request, token, worldId)).active_run_id).toBeNull();
});
