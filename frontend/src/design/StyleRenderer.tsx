import { lazy, Suspense, type ComponentType } from "react";
import catalog from "./catalog.json";
import type { DesignProject } from "./types";

const entries = import.meta.glob<{ default: ComponentType<{ project: DesignProject }> }>("./styles/*/Landing.tsx");
const pages = new Map(catalog.flatMap(style => {
  const load = style.entry && entries[style.entry];
  return load ? [[`${style.id}@${style.version}`, lazy(load)] as const] : [];
}));

export function supportsStyle(style: string, version: number) {
  return (style === "legacy" && version === 1) || pages.has(`${style}@${version}`);
}

export default function StyleRenderer({ project }: { project: DesignProject }) {
  const Page = pages.get(`${project.style}@${project.version}`);
  if (!Page) return <p role="alert">Ce style nécessite une mise à jour de l’application.</p>;
  return <Suspense fallback={<main style={{ background: "#111411", color: "#f4f1e9", minHeight: "100vh", padding: "10vw" }} aria-busy="true">Chargement de la page…</main>}>
    <Page project={project} />
  </Suspense>;
}
