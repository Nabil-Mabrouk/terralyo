import { appearanceProps } from "./appearance";
import { useEffect, useState } from "react";
import SEO from "../components/seo/SEO";
import StyleRenderer from "./StyleRenderer";
import type { DesignPreview } from "./galleryTypes";
import Hero from "../components/blocks/Hero";
import EmailCapture from "../components/blocks/EmailCapture";
import "../landing.css";

/** Document isolé : aucune donnée chargée par URL, aucune création ni capture. */
export default function PreviewPage() {
  const [preview, setPreview] = useState<DesignPreview | null>(null);
  useEffect(() => {
    function receive(event: MessageEvent) {
      if (event.origin !== window.location.origin || event.source !== window.parent || window.parent === window) return;
      if (event.data?.type === "gitsky:design-preview" && event.data.payload?.design) setPreview(event.data.payload);
    }
    window.addEventListener("message", receive);
    if (window.parent !== window) window.parent.postMessage({ type: "gitsky:preview-ready" }, window.location.origin);
    return () => window.removeEventListener("message", receive);
  }, []);
  return <>
    <SEO title="Aperçu du style" noindex />
    {!preview ? <p style={{ padding: 32 }}>Ouvrez un aperçu depuis la galerie de styles.</p>
      : preview.design.style !== "legacy" ? <StyleRenderer project={preview.design} />
      : <div className="landing" data-skin={preview.landing?.skin ?? "clean"} {...appearanceProps(preview.design)}
          onSubmitCapture={event => { event.preventDefault(); event.stopPropagation(); }}>
          <nav className="site-nav"><a className="brand" href="#">{preview.landing?.blocks.find(b => b.type === "hero")?.headline}</a><span>Connexion</span></nav>
          {preview.landing?.blocks.map((block, i) => block.type === "hero"
            ? <Hero key={i} block={block} heroImage={preview.landing?.hero_image ?? ""} />
            : block.type === "email_capture" ? <EmailCapture key={i} block={block} project="preview" domain="" /> : null)}
          <footer className="site-footer">Aperçu — les formulaires ne transmettent aucune donnée.</footer>
        </div>}
  </>;
}
