import { appearanceProps } from "../../appearance";
import type { DesignProject } from "../../types";
import AccountLinks from "../../AccountLinks";
import "./folio.css";
import "../../project.css";

export default function FolioLanding({ project }: { project: DesignProject }) {
  const c = project.content;
  return <div className="folio" {...appearanceProps(project)}>
    <a className="folio-skip" href="#main">Aller au contenu</a>
    <header className="folio-nav"><a href="#main" className="folio-brand">{c.brand}<span aria-hidden="true">✳</span></a><span className="folio-edition">Une idée, un point de vue.</span><AccountLinks /><a href={c.primary.target}>Ouvrir le cahier ↗</a></header>
    <main id="main">
      {c.notice && <p className="folio-notice">{c.notice}</p>}
      <section className="folio-hero" aria-labelledby="folio-title">
        <p className="folio-kicker">{c.eyebrow}</p>
        <h1 id="folio-title">{c.headline}<em>{c.accent}</em></h1>
        <div className="folio-hero-bottom"><div className="folio-seal" aria-hidden="true"><span>F</span><small>FORME LIBRE</small></div><div><p>{c.description}</p><a className="folio-button" href={c.primary.target}>{c.primary.label}<span>↗</span></a></div><span className="folio-margin-note">L’intention<br />avant la forme.<br /><b>↓</b></span></div>
        <div className="folio-art" aria-hidden="true"><i/><i/><i/><i/><span>01 — ÉTUDE DE FORMES</span></div>
      </section>
      <section id="workflow" className="folio-chapters" aria-labelledby="folio-chapters-title"><div className="folio-section-label"><span>01 / LE CAHIER</span><span>{c.brand}</span></div><h2 id="folio-chapters-title">Une idée se construit.<br /><em>Page après page.</em></h2>{c.chapters.map((chapter, i) => <article className="folio-chapter" key={chapter.title}><span className="folio-number">0{i + 1}</span><div><p className="folio-kicker">{chapter.label}</p><h3>{chapter.title}</h3></div><div><p>{chapter.description}</p><ul>{chapter.lines.map(line => <li key={line}>{line}</li>)}</ul></div></article>)}</section>
      <section id="architecture" className="folio-principles" aria-labelledby="folio-principles-title"><p className="folio-kicker">02 / LES PRINCIPES</p><h2 id="folio-principles-title">Ce qui nous<br /><em>met en mouvement.</em></h2><div>{c.features.map((feature, i) => <article key={feature.title}><span>({i + 1})</span><h3>{feature.title}</h3><p>{feature.description}</p></article>)}</div></section>
      <section className="folio-faq" aria-labelledby="folio-faq-title"><h2 id="folio-faq-title">En marge,<br /><em>quelques réponses.</em></h2><div>{c.faq.map(item => <details key={item.question}><summary>{item.question}<span aria-hidden="true">↗</span></summary><p>{item.answer}</p></details>)}</div></section>
      <section id="start" className="folio-closing"><p className="folio-kicker">LA PAGE SUIVANTE</p><h2>{c.closing.headline}</h2><p>{c.closing.description}</p>{c.closing.command && <pre><code>{c.closing.command}</code></pre>}<a className="folio-button" href={c.secondary.target}>{c.secondary.label}<span>↗</span></a></section>
    </main><footer className="folio-footer"><a href="#main">{c.brand} ↑</a><p>{c.footer}</p><span>FIN DU CAHIER / À SUIVRE</span></footer>
  </div>;
}
