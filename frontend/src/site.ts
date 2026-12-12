// Identité du site pour le SEO (components/seo/SEO.tsx), lue UNE fois au
// chargement dans les balises d'index.html — généré depuis project.title,
// project.description et project.og_image (.copier-answers.yml). index.html
// reste ainsi la seule source : rien à dupliquer ici.

function meta(selector: string): string {
  return document.head.querySelector(selector)?.getAttribute("content") ?? "";
}

export const SITE = {
  name: meta('meta[name="application-name"]') || document.title,
  title: document.title,
  description: meta('meta[name="description"]'),
  image: meta('meta[property="og:image"]'),
};
