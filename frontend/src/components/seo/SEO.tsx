import { useEffect, useLayoutEffect } from "react";
import { useLocation } from "react-router-dom";
import { SITE } from "../../site";

// SEO du châssis (Chap 10, audit SEO du 2026-12-07). Le livre prévoyait
// react-helmet-async ; on s'en passe (écart assumé) : ces quelques balises se
// gèrent sans dépendance, en MODIFIANT celles déjà présentes dans index.html
// (titre, description, Open Graph) au lieu d'en ajouter — jamais de doublon.
//
// - <SeoDefaults />, monté dans main.tsx (hors de App.tsx que les projets
//   personnalisent), remet à chaque changement de page les valeurs du site,
//   la canonical de la page et un `noindex` sur les pages privées. C'est un
//   effet de MISE EN PAGE : il passe avant les effets des pages.
// - <SEO title description image noindex />, rendu par une page, précise
//   ensuite SES valeurs.

export type SeoProps = {
  title?: string;
  description?: string;
  image?: string;
  noindex?: boolean;
};

// Même liste que le robots.txt du backend (app/core/seo.py, PRIVATE_PATHS).
export const PRIVATE_PREFIXES = [
  "/admin",
  "/login",
  "/account",
  "/change-password",
  "/forgot-password",
  "/reset-password",
  "/invite",
];

export function isPrivatePath(pathname: string): boolean {
  return PRIVATE_PREFIXES.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

function upsertMeta(attr: "name" | "property", key: string, content: string | null) {
  let el = document.head.querySelector<HTMLMetaElement>(`meta[${attr}="${key}"]`);
  if (content === null || content === "") {
    el?.remove();
    return;
  }
  if (!el) {
    el = document.createElement("meta");
    el.setAttribute(attr, key);
    document.head.appendChild(el);
  }
  el.setAttribute("content", content);
}

function upsertCanonical(href: string) {
  let el = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  if (!el) {
    el = document.createElement("link");
    el.setAttribute("rel", "canonical");
    document.head.appendChild(el);
  }
  el.setAttribute("href", href);
}

function absolute(url: string): string {
  return /^https?:\/\//.test(url) ? url : `${window.location.origin}${url}`;
}

export function applySeo(pathname: string, props: SeoProps = {}): void {
  const title = props.title ? `${props.title} · ${SITE.name}` : SITE.title;
  const description = props.description ?? SITE.description;
  const image = props.image ?? SITE.image;
  const url = `${window.location.origin}${pathname}`;
  const noindex = props.noindex ?? isPrivatePath(pathname);

  document.title = title;
  upsertMeta("name", "description", description || null);
  upsertMeta("name", "robots", noindex ? "noindex, nofollow" : null);
  upsertCanonical(url);
  upsertMeta("property", "og:title", title);
  upsertMeta("property", "og:description", description || null);
  upsertMeta("property", "og:url", url);
  upsertMeta("property", "og:image", image ? absolute(image) : null);
  upsertMeta("name", "twitter:title", title);
  upsertMeta("name", "twitter:description", description || null);
}

export function SeoDefaults() {
  const { pathname } = useLocation();
  useLayoutEffect(() => {
    applySeo(pathname);
  }, [pathname]);
  return null;
}

export default function SEO({ title, description, image, noindex }: SeoProps) {
  const { pathname } = useLocation();
  useEffect(() => {
    applySeo(pathname, { title, description, image, noindex });
  }, [pathname, title, description, image, noindex]);
  return null;
}
