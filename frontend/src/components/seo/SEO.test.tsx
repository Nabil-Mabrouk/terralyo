import type { ReactElement } from "react";
import { render } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

// SITE est lu dans index.html au chargement : on fixe ici l'identité du site.
vi.mock("../../site", () => ({
  SITE: {
    name: "Wavora",
    title: "Wavora — Le studio vocal",
    description: "Analysez et montez vos voix.",
    image: "https://wavora.gitsky.com/og.png",
  },
}));

import SEO, { SeoDefaults, isPrivatePath } from "./SEO";

function head(selector: string): string | null {
  return document.head.querySelector(selector)?.getAttribute("content") ?? null;
}

function canonical(): string | null {
  return document.head.querySelector('link[rel="canonical"]')?.getAttribute("href") ?? null;
}

function renderAt(path: string, page: ReactElement = <p>page</p>) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <SeoDefaults />
      <Routes>
        <Route path="*" element={page} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  document.head.innerHTML =
    '<meta name="description" content="statique">' +
    '<meta property="og:title" content="statique">';
  document.title = "statique";
});

describe("SEO du châssis", () => {
  it("pose les valeurs du site, la canonical et l'Open Graph sur une page publique", () => {
    renderAt("/radio");
    expect(document.title).toBe("Wavora — Le studio vocal");
    expect(head('meta[name="description"]')).toBe("Analysez et montez vos voix.");
    expect(canonical()).toBe(`${window.location.origin}/radio`);
    expect(head('meta[property="og:url"]')).toBe(`${window.location.origin}/radio`);
    expect(head('meta[property="og:image"]')).toBe("https://wavora.gitsky.com/og.png");
    expect(head('meta[name="robots"]')).toBeNull();
  });

  it("modifie les balises existantes au lieu d'en ajouter (jamais de doublon)", () => {
    renderAt("/");
    expect(document.head.querySelectorAll('meta[name="description"]')).toHaveLength(1);
    expect(document.head.querySelectorAll('meta[property="og:title"]')).toHaveLength(1);
  });

  it("met noindex sur les pages privées", () => {
    for (const path of ["/login", "/admin/users", "/account", "/reset-password/abc", "/invite/xyz"]) {
      renderAt(path);
      expect(head('meta[name="robots"]'), path).toBe("noindex, nofollow");
    }
  });

  it("une page précise son titre et sa description, préfixés du nom du site", () => {
    renderAt("/learn/intro", <SEO title="Introduction" description="Premiers pas." />);
    expect(document.title).toBe("Introduction · Wavora");
    expect(head('meta[name="description"]')).toBe("Premiers pas.");
    expect(head('meta[property="og:title"]')).toBe("Introduction · Wavora");
  });

  it("une page peut se retirer elle-même de l'index", () => {
    renderAt("/brouillon", <SEO title="Brouillon" noindex />);
    expect(head('meta[name="robots"]')).toBe("noindex, nofollow");
  });

  it("ne confond pas une page publique avec un préfixe privé", () => {
    expect(isPrivatePath("/administration-publique")).toBe(false);
    expect(isPrivatePath("/login")).toBe(true);
    expect(isPrivatePath("/admin/fleet")).toBe(true);
  });
});
