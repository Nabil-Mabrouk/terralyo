import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import AccountLinks from "./AccountLinks";
import type { DesignProject } from "./types";
import Orbital from "./styles/orbital/Landing";
import Folio from "./styles/folio/Landing";
import Prisme from "./styles/prisme/Landing";
import orbitalStarter from "./styles/orbital/starter.json";
import folioStarter from "./styles/folio/starter.json";
import prismeStarter from "./styles/prisme/starter.json";

const mockAuth = vi.fn();
vi.mock("../context/AuthContext", () => ({ useOptionalAuth: () => mockAuth() }));
vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("./styles/orbital/OrbitalScene", () => ({ default: () => <div /> }));
vi.mock("./styles/prisme/PrismScene", () => ({ default: () => <div /> }));

function stubHealth(modules: Record<string, boolean>) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(
    new Response(JSON.stringify({ modules }), { status: 200, headers: { "Content-Type": "application/json" } })));
}

afterEach(() => { vi.unstubAllGlobals(); mockAuth.mockReset(); });

describe("AccountLinks, liens de compte des landings stylées", () => {
  it("propose la connexion à un visiteur, même sans AuthProvider", () => {
    mockAuth.mockReturnValue(null);
    stubHealth({});
    render(<AccountLinks />);
    expect(screen.getByText("nav.login")).toHaveAttribute("href", "/login");
  });

  it("donne l'admin et la déconnexion à un admin, Apprendre si tutorials est actif", async () => {
    const logout = vi.fn();
    mockAuth.mockReturnValue({ user: { role: "admin" }, logout });
    stubHealth({ tutorials: true });
    render(<AccountLinks />);
    expect(screen.getByText("admin.nav")).toHaveAttribute("href", "/admin");
    await waitFor(() => expect(screen.getByText("nav.learn")).toHaveAttribute("href", "/learn"));
    fireEvent.click(screen.getByText("nav.logout"));
    expect(logout).toHaveBeenCalled();
    expect(screen.queryByText("nav.login")).not.toBeInTheDocument();
  });

  it("reste inerte dans l'aperçu de la galerie (iframe)", () => {
    mockAuth.mockReturnValue({ user: { role: "admin" }, logout: vi.fn() });
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    const top = vi.spyOn(window, "top", "get").mockReturnValue({} as Window);
    render(<AccountLinks />);
    expect(screen.queryAllByRole("link")).toHaveLength(0);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByText("nav.login")).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
    top.mockRestore();
  });

  it.each([
    ["orbital", Orbital, orbitalStarter],
    ["folio", Folio, folioStarter],
    ["prisme", Prisme, prismeStarter],
  ])("le style %s affiche un lien de connexion dans son en-tête", (style, Landing, starter) => {
    mockAuth.mockReturnValue(null);
    stubHealth({});
    const project = { style, version: 1, effects: "essential", brief: "", content: starter.content } as unknown as DesignProject;
    render(<Landing project={project} />);
    const login = screen.getByText("nav.login");
    expect(login).toHaveAttribute("href", "/login");
    expect(login.closest("header")).not.toBeNull();
  });
});
