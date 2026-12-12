import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import PrismScene from "./PrismScene";
import { createScene } from "./scene";

vi.mock("./scene", () => ({ createScene: vi.fn() }));
const controls = { setExpanded: vi.fn(), setPaused: vi.fn(), dispose: vi.fn() };
let reduced = false;
beforeEach(() => {
  vi.clearAllMocks(); reduced = false;
  vi.stubGlobal("matchMedia", vi.fn(() => ({ matches: reduced, addEventListener: vi.fn(), removeEventListener: vi.fn() })));
  vi.stubGlobal("IntersectionObserver", undefined);
  vi.mocked(createScene).mockReturnValue(controls);
});
afterEach(() => vi.unstubAllGlobals());

describe("Progressive enhancement Prisme", () => {
  it("n'initialise pas WebGL en mode essential et conserve la structure interactive", () => {
    render(<PrismScene effects="essential" />);
    expect(createScene).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: /Ouvrir/ }));
    expect(screen.getByRole("button", { name: /Resserrer/ })).toHaveAttribute("aria-pressed", "true");
  });
  it("respecte la réduction des animations sans initialiser la scène", () => {
    reduced = true;
    render(<PrismScene effects="enhanced" />);
    expect(createScene).not.toHaveBeenCalled();
    expect(screen.getByText("ÉTUDE DE LUMIÈRE / STATIQUE")).toBeInTheDocument();
  });
  it("relie pause, expansion et nettoyage à la scène", async () => {
    const { unmount } = render(<PrismScene effects="enhanced" />);
    await screen.findByText("LUMIÈRE / 3D");
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    expect(controls.setPaused).toHaveBeenLastCalledWith(true);
    fireEvent.click(screen.getByRole("button", { name: /Ouvrir/ }));
    expect(controls.setExpanded).toHaveBeenLastCalledWith(true);
    unmount(); expect(controls.dispose).toHaveBeenCalledOnce();
  });
  it("conserve le repli si le renderer échoue", async () => {
    vi.mocked(createScene).mockImplementation(() => { throw new Error("WebGL unavailable"); });
    render(<PrismScene effects="enhanced" />);
    await waitFor(() => expect(createScene).toHaveBeenCalled());
    expect(screen.getByText("ÉTUDE DE LUMIÈRE / STATIQUE")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Pause" })).not.toBeInTheDocument();
  });
});
