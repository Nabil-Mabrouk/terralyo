export interface DesignContent {
  brand: string;
  eyebrow: string;
  headline: string;
  accent: string;
  description: string;
  primary: { label: string; target: string };
  secondary: { label: string; target: string };
  scene_labels: [string, string, string];
  chapters: { title: string; description: string; label: string; lines: string[] }[];
  features: { title: string; description: string }[];
  faq: { question: string; answer: string }[];
  closing: { headline: string; description: string; command?: string };
  footer: string;
  notice?: string;
}
export type FontChoice = "default" | "sans" | "serif" | "humanist" | "mono";
export interface DesignAppearance {
  colors?: Record<string, string>;
  heading_font?: FontChoice;
  body_font?: FontChoice;
}
export interface DesignProject {
  appearance?: DesignAppearance;
  style: string;
  version: number;
  effects: "essential" | "enhanced";
  content: DesignContent;
  brief: string;
}
