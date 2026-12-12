import { useEffect, useState } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { apiFetch } from "../../api";
import "./admin-theme.css";

interface Tab {
  key: string;
  labelKey: string;
  path: string;
  moduleFlag: string;
}

// Boutique reste hors périmètre : ni page ni backend n'existent encore pour
// lui. Ajouter un onglet plus tard = une entrée ici + sa route dans App.tsx,
// rien d'autre à changer — la découverte des modules actifs est déjà
// générique (GET /api/admin/modules).
// moduleFlag "security_middleware" (pas "security") : GET /api/admin/modules
// reflète les clés MODULE_FLAGS sans le préfixe "module_".
// users/waitlist/activity : onglets SHELL (Chap 9, Chap 28) — toujours
// présents dès que le dashboard admin existe, pas liés à un module optionnel
// précis. D'où moduleFlag "admin" (le shell lui-même) plutôt qu'un flag
// dédié qui n'existe pas — GET /api/admin/modules n'est de toute façon
// joignable QUE si module_admin, donc la clé "admin" y est forcément
// présente et vraie.
const TABS: Tab[] = [
  { key: "fleet", labelKey: "admin.tabs.fleet", path: "/admin/fleet", moduleFlag: "fleet" },
  { key: "activity", labelKey: "admin.tabs.activity", path: "/admin/activity", moduleFlag: "fleet" },
  { key: "leads", labelKey: "admin.tabs.leads", path: "/admin/leads", moduleFlag: "fleet" },
  { key: "maintenance", labelKey: "admin.tabs.maintenance", path: "/admin/maintenance", moduleFlag: "fleet" },
  { key: "users", labelKey: "admin.tabs.users", path: "/admin/users", moduleFlag: "admin" },
  { key: "waitlist", labelKey: "admin.tabs.waitlist", path: "/admin/waitlist", moduleFlag: "admin" },
  { key: "security", labelKey: "admin.tabs.security", path: "/admin/security", moduleFlag: "security_middleware" },
  { key: "tutorials", labelKey: "admin.tabs.tutorials", path: "/learn", moduleFlag: "tutorials" },
  // Distinct de l'onglet "leads" ci-dessus (fleet, cross-projets) : celui-ci
  // ne montre QUE les leads DE ce projet, réservé à module_leads.
  { key: "projectLeads", labelKey: "admin.tabs.projectLeads", path: "/admin/project-leads", moduleFlag: "leads" },
];

// Mesure d'audience : déléguée à l'instance Umami partagée (Chap 13), qui a
// remplacé l'ancien onglet Analytics maison le 2026-11-27. Lien externe vers
// le tableau de bord Umami, affiché seulement quand /health expose la config
// `umami` (UMAMI_SCRIPT_URL posé sur le serveur) — l'URL du tableau de bord
// est l'origine du script de suivi (https://stats.<domaine>/s.js).
export function umamiDashboardUrl(health: unknown): string | null {
  const scriptUrl = (health as { umami?: { script_url?: unknown } } | null)?.umami?.script_url;
  if (typeof scriptUrl !== "string") return null;
  try {
    const url = new URL(scriptUrl);
    return url.protocol === "https:" ? url.origin : null;
  } catch {
    return null;
  }
}

export default function AdminLayout() {
  const { t } = useTranslation();
  const location = useLocation();
  const [modules, setModules] = useState<Record<string, boolean> | null>(null);
  const [audienceUrl, setAudienceUrl] = useState<string | null>(null);

  useEffect(() => {
    apiFetch("/api/admin/modules").then(async (r) => {
      if (r.ok) setModules((await r.json()) as Record<string, boolean>);
    });
    apiFetch("/health")
      .then(async (r) => (r.ok ? setAudienceUrl(umamiDashboardUrl(await r.json())) : null))
      .catch(() => {
        // Lien optionnel : une panne de /health ne doit pas casser l'admin.
      });
  }, []);

  const visibleTabs = TABS.filter((tab) => modules?.[tab.moduleFlag]);

  return (
    <div className="admin-shell flex flex-col md:flex-row">
      <aside className="admin-sidebar w-full md:w-60 shrink-0 p-4">
        <nav className="flex flex-wrap md:grid gap-1">
          {visibleTabs.map((tab) => (
            <Link
              key={tab.key}
              to={tab.path}
              className={`admin-nav-link ${
                location.pathname.startsWith(tab.path) ? "active" : ""
              }`}
            >
              {t(tab.labelKey)}
            </Link>
          ))}
          {audienceUrl && (
            <a
              href={audienceUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="admin-nav-link"
            >
              {t("admin.tabs.audience")}
            </a>
          )}
        </nav>
      </aside>
      <main className="min-w-0 flex-1 p-4 md:p-8">
        <Outlet />
      </main>
    </div>
  );
}
