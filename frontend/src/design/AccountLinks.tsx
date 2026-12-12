import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useOptionalAuth } from "../context/AuthContext";
import { apiFetch } from "../api";
import "./account.css";

// Liens de compte des landings stylées (orbital, folio, prisme) : les styles
// remplacent toute la page, barre comprise ; sans ce composant, aucun chemin
// vers /login. Mêmes liens que components/layout/Navbar.tsx, sans le choix de
// langue. Dans l'aperçu de la galerie (iframe), un libellé inerte : un clic
// ne doit ni naviguer ni déconnecter l'opérateur.
export default function AccountLinks() {
  const { t } = useTranslation();
  const auth = useOptionalAuth();
  const [tutorials, setTutorials] = useState(false);
  const inPreview = typeof window !== "undefined" && window.self !== window.top;

  useEffect(() => {
    if (inPreview) return;
    apiFetch("/health")
      .then(async (r) => (r.ok ? ((await r.json()) as { modules?: Record<string, boolean> }) : null))
      .then((data) => setTutorials(Boolean(data?.modules?.tutorials)))
      .catch(() => setTutorials(false));
  }, [inPreview]);

  if (inPreview) {
    return <span className="gs-account"><span>{t("nav.login")}</span></span>;
  }
  const user = auth?.user;
  return (
    <span className="gs-account">
      {tutorials && <a href="/learn">{t("nav.learn")}</a>}
      {user?.role === "admin" && <a href="/admin">{t("admin.nav")}</a>}
      {user ? (
        <button type="button" onClick={auth?.logout}>{t("nav.logout")}</button>
      ) : (
        <a href="/login">{t("nav.login")}</a>
      )}
    </span>
  );
}
