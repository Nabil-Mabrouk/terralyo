import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import "./index.css";
import "./i18n";
import { AuthProvider } from "./context/AuthContext";
import App from "./App";
import UmamiTracker from "./components/analytics/UmamiTracker";
import { SeoDefaults } from "./components/seo/SEO";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider>
        {/* SEO (Chap 10) : titre, description, canonical et noindex des pages
            privées, remis à chaque navigation ; une page précise les siens
            avec <SEO />. */}
        <SeoDefaults />
        <App />
        {/* Mesure d'audience (Chap 13) : inerte tant que /health n'a pas de clé umami. */}
        {window.location.pathname !== "/design-preview" && <UmamiTracker />}
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
);
