import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Folio from "./folio/Landing";
import Prisme from "./prisme/Landing";
import folio from "./folio/starter.json";
import prisme from "./prisme/starter.json";
import type { DesignContent, DesignProject } from "../types";

vi.mock("./prisme/PrismScene", () => ({ default: () => <div data-testid="scene" /> }));

describe.each([
  { style: "folio", Page: Folio, starter: folio },
  { style: "prisme", Page: Prisme, starter: prisme },
])("Contenu et navigation $style", ({ style, Page, starter }) => {
  it("conserve le contenu du projet et toutes les destinations sans dépendre de la 3D", () => {
    const project: DesignProject = { style, version: 1, effects: "essential", brief: starter.brief,
      content: { ...starter.content, brand: "Un nom de projet très long", description: "Une promesse propre au projet." } as DesignContent };
    const { container } = render(<Page project={project} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(project.content.headline);
    expect(screen.getByText(project.content.description)).toBeInTheDocument();
    for (const link of container.querySelectorAll<HTMLAnchorElement>('a[href^="#"]')) {
      expect(container.querySelector(link.hash)).not.toBeNull();
    }
    expect(container.querySelector("canvas")).toBeNull();
    const question = screen.getByText(project.content.faq[0].question);
    fireEvent.click(question);
    expect(question.closest("details")).toHaveAttribute("open");
  });
});
