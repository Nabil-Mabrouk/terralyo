import { describe, it, expect } from "vitest";
import { appearanceProps, contrast, fonts } from "./appearance";

describe("Personnalisation du rendu", () => {
  it("conserve les styles existants sans personnalisation", () => {
    expect(appearanceProps({ style: "folio", version: 1 }).style).toEqual({});
  });
  it("applique uniquement les tokens déclarés et les polices connues", () => {
    const props = appearanceProps({ style: "folio", version: 1, appearance: {
      colors: { accent: "#123456", unknown: "#ffffff", background: "url(example)" },
      heading_font: "sans", body_font: "serif",
    } });
    expect(props.style["--folio-red"]).toBe("#123456");
    expect(props.style["--folio-paper"]).toBeUndefined();
    expect(props.style["--design-heading-font"]).toBe(fonts.sans);
    expect(props.style.fontFamily).toBe(fonts.serif);
    expect(props["data-heading-font"]).toBe("custom");
  });
  it("calcule le contraste et garde les boutons classiques lisibles", () => {
    expect(contrast("#000000", "#ffffff")).toBe(21);
    expect(contrast("#123456", "#123456")).toBe(1);
    expect(appearanceProps({ style: "legacy", version: 1, appearance: { colors: { accent: "#ffffff" } } }).style["--color-primary-foreground"]).toBe("#111111");
  });
});
