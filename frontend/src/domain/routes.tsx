// Routes métier du projet — jamais réécrit par copier update.
//
// Équivalent frontend de app/domain/routers.py : déclarez vos pages ICI,
// jamais dans App.tsx (châssis). Chemins RELATIFS, sans "/" initial.
// Les pages World Factory sont chargées à la demande : three.js n'entre pas
// dans le bundle de la landing. L'accès est vérifié côté serveur
// (WF_MIN_ROLE) ; le garde frontend n'est que de l'UX.
import { lazy, Suspense, type ReactNode } from "react";
import { Route } from "react-router-dom";

const WorldsPage = lazy(() => import("./worldfactory/features/WorldsPage"));
const StudioPage = lazy(() => import("./worldfactory/features/StudioPage"));
// Rendu piloté par l'agent de QA visuelle (M5) : sans session, le jeton du
// worker est injecté par l'agent hors du JavaScript de la page.
const CapturePage = lazy(() => import("./worldfactory/features/CapturePage"));

function Lazy({ children }: { children: ReactNode }) {
  return <Suspense fallback={<div style={{ padding: 40 }}>Chargement du studio…</div>}>{children}</Suspense>;
}

export const domainRoutes = (
  <>
    <Route path="studio" element={<Lazy><WorldsPage /></Lazy>} />
    <Route path="studio/:worldId" element={<Lazy><StudioPage /></Lazy>} />
    <Route path="wf-capture" element={<Lazy><CapturePage /></Lazy>} />
  </>
);
