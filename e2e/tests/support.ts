import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { NetCut } from "./netcut";

export const API = process.env.E2E_API_URL ?? "http://localhost:8000";
export const EMAIL = process.env.E2E_ADMIN_EMAIL ?? "admin@terralyo-e2e.dev";
export const PASSWORD = process.env.E2E_ADMIN_PASSWORD ?? "";
// The browser reaches the API through this proxy (Vite: VITE_API_URL=http://localhost:8010).
export const net = new NetCut(Number(process.env.E2E_PROXY_PORT ?? 8010), Number(new URL(API).port || 80));

/** Start/stop the cuttable proxy around the tests of the calling spec file. */
export function useProxy() {
  test.beforeAll(async () => net.start());
  test.afterAll(async () => net.stop());
}

export function evidenceDir(milestone: string): string {
  const here = path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"));
  const dir = path.resolve(here, `../../docs/world-factory/development/evidence/${milestone}`);
  fs.mkdirSync(dir, { recursive: true });
  return dir;
}

export async function apiToken(request: APIRequestContext): Promise<string> {
  expect(PASSWORD, "E2E_ADMIN_PASSWORD must be set").not.toBe("");
  const response = await request.post(`${API}/api/auth/login`, { data: { email: EMAIL, password: PASSWORD } });
  expect(response.ok()).toBeTruthy();
  return ((await response.json()) as { access_token: string }).access_token;
}

export async function login(page: Page) {
  await page.goto("/login");
  await page.locator('input[type="email"]').fill(EMAIL);
  await page.locator('input[type="password"]').fill(PASSWORD);
  await page.locator("form button").click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"));
}

export async function workHead(request: APIRequestContext, token: string, worldId: string) {
  const world = await (await request.get(`${API}/api/wf/v1/worlds/${worldId}`, {
    headers: { Authorization: `Bearer ${token}` } })).json();
  return world.branch as { branch_id: string; work_head: string; active_run_id: string | null };
}
