import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import CreateProject from "./CreateProject";
import catalog from "../../design/catalog.json";
import starter from "../../design/styles/orbital/starter.json";

vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (key: string) => key, i18n: { language: "fr" } }) }));
const response = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
let fetchMock: Mock<(url: string, init?: RequestInit) => Promise<Response>>;
beforeEach(() => {
  localStorage.clear();
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  Object.defineProperty(HTMLDialogElement.prototype, "showModal", { configurable: true, value: function(this: HTMLDialogElement) { this.setAttribute("open", ""); } });
  Object.defineProperty(HTMLDialogElement.prototype, "close", { configurable: true, value: function(this: HTMLDialogElement) { this.removeAttribute("open"); } });
  fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith("/module-catalog")) return response(["admin", "fleet"]);
    if (url.endsWith("/design-catalog")) return response(catalog);
    if (url.endsWith("/design-preview")) {
      const request = JSON.parse(init!.body as string);
      return response({ design: { ...request.design, content: { ...starter.content, brand: request.name }, brief: starter.brief } });
    }
    return response({ project: { name: "mon-projet", status: "active" }, generated: true, github_repo: null, warnings: [] }, 201);
  });
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal"); Reflect.deleteProperty(HTMLDialogElement.prototype, "close"); });

function renderPage() { render(<StrictMode><MemoryRouter><CreateProject /></MemoryRouter></StrictMode>); }
async function openPreview() {
  await userEvent.click(await screen.findByRole("button", { name: "fleet.design.preview Orbital" }));
  const frame = screen.getByTitle("fleet.design.preview Orbital") as HTMLIFrameElement;
  fireEvent(window, new MessageEvent("message", { source: frame.contentWindow!, origin: window.location.origin, data: { type: "gitsky:preview-ready" } }));
  await waitFor(() => expect(screen.getByRole("button", { name: /fleet.design.choose Orbital/ })).toBeEnabled());
  return frame;
}
function createdBody() {
  const call = fetchMock.mock.calls.find(([url]) => url.endsWith("/api/fleet/projects"));
  return JSON.parse(call![1]!.body as string);
}

describe("Galerie → aperçu → choix → création", () => {
  it("met à jour l’iframe sans requête, conserve le choix et annule les modifications non confirmées", async () => {
    renderPage(); await userEvent.type(screen.getByPlaceholderText("fleet.create.namePlaceholder"), "mon-projet");
    const frame = await openPreview();
    const post = vi.spyOn(frame.contentWindow!, "postMessage");
    const calls = fetchMock.mock.calls.length;
    fireEvent.change(screen.getByLabelText("Accent", { exact: true }), { target: { value: "#117755" } });
    await userEvent.selectOptions(screen.getByLabelText("fleet.design.heading_font"), "serif");
    expect(fetchMock.mock.calls.length).toBe(calls);
    await waitFor(() => expect(post).toHaveBeenLastCalledWith(expect.objectContaining({ payload: expect.objectContaining({ design: expect.objectContaining({ appearance: { colors: { accent: "#117755" }, heading_font: "serif" } }) }) }), window.location.origin));
    await userEvent.click(screen.getByRole("button", { name: /fleet.design.choose Orbital/ }));
    await openPreview();
    expect(screen.getByLabelText("fleet.design.heading_font")).toHaveValue("serif");
    await userEvent.click(screen.getByRole("button", { name: "fleet.design.reset" }));
    expect(screen.getByLabelText("fleet.design.heading_font")).toHaveValue("default");
    await userEvent.click(screen.getByRole("button", { name: "fleet.design.close" }));
    await userEvent.click(screen.getByText("fleet.create.submit"));
    await screen.findByText("fleet.create.doneTitle");
    expect(createdBody().design.appearance).toEqual({ colors: { accent: "#117755" }, heading_font: "serif" });
  });
  it("fermer un aperçu conserve le style précédent et ne crée rien", async () => {
    renderPage(); await userEvent.type(screen.getByPlaceholderText("fleet.create.namePlaceholder"), "mon-projet");
    await openPreview();
    fireEvent(screen.getByRole("dialog"), new Event("close"));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => url.endsWith("/api/fleet/projects"))).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "fleet.design.close" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await userEvent.click(screen.getByText("fleet.create.submit"));
    await screen.findByText("fleet.create.doneTitle");
    expect(createdBody().design.style).toBe("legacy");
  });
  it("transmet le style confirmé, sa version, les effets et la description", async () => {
    renderPage(); await userEvent.type(screen.getByPlaceholderText("fleet.create.namePlaceholder"), "mon-projet");
    await userEvent.type(screen.getByPlaceholderText("fleet.design.descriptionPlaceholder"), "Notre projet de recherche");
    const frame = await openPreview();
    await userEvent.click(screen.getByRole("button", { name: "fleet.design.mobile" }));
    expect(frame.style.width).toBe("390px");
    await userEvent.selectOptions(screen.getByLabelText("fleet.design.effects"), "essential");
    await waitFor(() => expect(screen.getByRole("button", { name: /fleet.design.choose Orbital/ })).toBeEnabled());
    await userEvent.click(screen.getByRole("button", { name: /fleet.design.choose Orbital/ }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await userEvent.click(screen.getByText("fleet.create.submit"));
    await screen.findByText("fleet.create.doneTitle");
    expect(createdBody().design).toEqual({ style: "orbital", version: 1, effects: "essential", description: "Notre projet de recherche" });
  });
  it("un aperçu en erreur ne peut pas être choisi et peut être relancé", async () => {
    const normal = fetchMock.getMockImplementation()!;
    let failed = false;
    fetchMock.mockImplementation(async (url, init) => {
      if (url.endsWith("/design-preview") && !failed) { return response({ detail: "indisponible" }, 503); }
      return normal(url, init);
    });
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "fleet.design.preview Orbital" }));
    expect(await screen.findByText("fleet.design.previewError")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /fleet.design.choose Orbital/ })).toBeDisabled();
    failed = true;
    await userEvent.click(screen.getByRole("button", { name: "fleet.design.retry" }));
    const frame = screen.getByTitle("fleet.design.preview Orbital") as HTMLIFrameElement;
    fireEvent(window, new MessageEvent("message", { source: frame.contentWindow!, origin: window.location.origin, data: { type: "gitsky:preview-ready" } }));
    await waitFor(() => expect(screen.getByRole("button", { name: /fleet.design.choose Orbital/ })).toBeEnabled());
  });
  it("une perte de réseau à la création réactive le formulaire", async () => {
    const normal = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation((url, init) => url.endsWith("/api/fleet/projects") ? Promise.reject(new Error("offline")) : normal(url, init));
    renderPage(); await userEvent.type(screen.getByPlaceholderText("fleet.create.namePlaceholder"), "mon-projet");
    await userEvent.click(screen.getByText("fleet.create.submit"));
    expect(await screen.findByText("fleet.create.genericError")).toBeInTheDocument();
    expect(screen.getByText("fleet.create.submit")).toBeEnabled();
  });
});
