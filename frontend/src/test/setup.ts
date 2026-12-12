// Setup global des tests Vitest : ajoute les matchers DOM de jest-dom
// (toBeInTheDocument, toHaveTextContent…) et nettoie le DOM entre chaque test.
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// Les tests des pages historiques restent indépendants du design choisi par
// le projet généré. Les tests Orbital rendent le style avec leurs propres données.
vi.mock("../design/project.json", () => ({ default: { style: "legacy", version: 1 } }));

afterEach(() => {
  cleanup();
});
