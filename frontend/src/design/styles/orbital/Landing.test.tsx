import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Landing from "./Landing";
import type { DesignProject } from "../../types";

vi.mock("./OrbitalScene", () => ({ default: () => <div data-testid="scene" /> }));
const project: DesignProject = {
  style: "orbital", version: 1, effects: "essential", brief: "Example",
  content: {
    brand: "Example", eyebrow: "Research", headline: "Relier les", accent: "idées.", description: "Un espace de travail.",
    primary: { label: "Explorer", target: "#workflow" }, secondary: { label: "Le socle", target: "#architecture" },
    scene_labels: ["Collecter", "Relier", "Décider"],
    chapters: [
      { title: "Rassembler", description: "Les sources", label: "Collecte", lines: ["Notes", "Articles"] },
      { title: "Partager", description: "Une synthèse", label: "Synthèse", lines: ["Décisions", "Questions"] },
    ],
    features: [{ title: "Une mémoire", description: "Garder les sources" }],
    faq: [{ question: "Disponible ?", answer: "Une démonstration" }],
    closing: { headline: "Commencez ici", description: "Depuis le dépôt", command: "python generate.py" },
    footer: "Example — démonstration",
  },
};

describe("Orbital, contenu propre au projet", () => {
  it("rend un seul h1, les destinations réelles et aucune marque GitSky codée en dur", () => {
    render(<Landing project={project} />);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.queryByText("GitSky")).not.toBeInTheDocument();
    for (const link of screen.getAllByRole("link")) {
      const href = link.getAttribute("href");
      if (href?.startsWith("#") && href.length > 1) expect(document.getElementById(href.slice(1))).not.toBeNull();
    }
  });
  it("change le chapitre sans perdre les contrôles ni modifier le contenu source", () => {
    render(<Landing project={project} />);
    const button = screen.getByRole("button", { name: /Partager/ });
    fireEvent.click(button);
    expect(button).toHaveAttribute("aria-pressed", "true");
    const panel = document.getElementById("chapter-preview")!;
    expect(within(panel).getByText("Décisions")).toBeInTheDocument();
    expect(within(panel).queryByText("Articles")).not.toBeInTheDocument();
  });
  it("confirme la copie seulement lorsque le presse-papiers réussit", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    render(<Landing project={project} />);
    fireEvent.click(screen.getByRole("button", { name: "Copier la commande" }));
    expect(await screen.findByText("Commande copiée.")).toBeInTheDocument();
    expect(writeText).toHaveBeenCalledWith("python generate.py");
  });
  it("laisse la commande sélectionnable en cas d'échec de copie", async () => {
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: vi.fn().mockRejectedValue(new Error("denied")) } });
    render(<Landing project={project} />);
    fireEvent.click(screen.getByRole("button", { name: "Copier la commande" }));
    expect(await screen.findByText(/Copie indisponible/)).toBeInTheDocument();
    expect(screen.queryByText("Commande copiée.")).not.toBeInTheDocument();
  });
});
