import type { CSSProperties } from "react";
import catalog from "./catalog.json";
import type { DesignProject, FontChoice } from "./types";
import "./appearance.css";

export const fonts: Record<Exclude<FontChoice, "default">, string> = {
  sans: 'Arial, Helvetica, sans-serif',
  serif: 'Georgia, "Times New Roman", serif',
  humanist: '"Trebuchet MS", Arial, sans-serif',
  mono: '"Courier New", monospace',
};

export function contrast(a: string, b: string) {
  const luminance = (hex: string) => {
    const rgb = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map(c => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
    return rgb[0] * 0.2126 + rgb[1] * 0.7152 + rgb[2] * 0.0722;
  };
  const x = luminance(a), y = luminance(b);
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}

/** Inline tokens win over style defaults; no arbitrary CSS or external font URL. */
export function appearanceProps(project: Pick<DesignProject, "style" | "version" | "appearance">) {
  const a = project.appearance;
  const style: CSSProperties & Record<string, string | undefined> = {};
  const entry = catalog.find(s => s.id === project.style && s.version === project.version);
  for (const slot of entry?.customization?.colors ?? []) {
    const value = a?.colors?.[slot.key];
    if (value && /^#[0-9a-f]{6}$/i.test(value)) style[slot.token] = value;
  }
  const heading = a?.heading_font && a.heading_font !== "default" ? fonts[a.heading_font] : undefined;
  const body = a?.body_font && a.body_font !== "default" ? fonts[a.body_font] : undefined;
  if (heading) { style["--design-heading-font"] = heading; style["--font-family-display"] = heading; }
  if (body) { style.fontFamily = body; style["--font-family-base"] = body; }
  if (project.style === "legacy" && a?.colors) {
    if (a.colors.background) { style["--surface"] = a.colors.background; style["--nav-bg"] = a.colors.background; }
    if (a.colors.accent) {
      style["--primary-ink"] = a.colors.accent;
      style["--color-primary-foreground"] = contrast(a.colors.accent, "#ffffff") >= contrast(a.colors.accent, "#111111") ? "#ffffff" : "#111111";
    }
  }
  return { style, "data-heading-font": heading ? "custom" : undefined };
}
