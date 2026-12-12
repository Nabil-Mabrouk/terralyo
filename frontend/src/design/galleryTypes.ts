import type { DesignProject, DesignAppearance } from "./types";
import type { LandingManifest } from "../components/blocks/types";

export interface DesignChoice {
  appearance?: DesignAppearance;
  style: string;
  version: number;
  effects: "essential" | "enhanced";
  description: string;
}
export interface StyleOption {
  customization?: { colors: { key: string; label: string; label_en: string; token: string; default: string }[] };
  id: string;
  version: number;
  name: string;
  name_en?: string;
  description: string;
  description_en?: string;
  effects: DesignChoice["effects"][];
  default_effects: DesignChoice["effects"];
  thumbnail: string;
}
export interface DesignPreview {
  design: DesignProject;
  landing?: Omit<LandingManifest, "project" | "domain">;
}
