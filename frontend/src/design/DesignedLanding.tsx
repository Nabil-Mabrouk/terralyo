import project from "./project.json";
import type { DesignProject } from "./types";
import StyleRenderer, { supportsStyle } from "./StyleRenderer";

export const hasDesignedLanding = project.style !== "legacy" && supportsStyle(project.style, project.version);

export default function DesignedLanding() {
  if (!hasDesignedLanding) return null;
  return <StyleRenderer project={project as unknown as DesignProject} />;
}
