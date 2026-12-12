import { appearanceProps } from "../../appearance";
import { useState } from "react";
import type { DesignProject } from "../../types";
import OrbitalScene from "./OrbitalScene";
import AccountLinks from "../../AccountLinks";
import "./orbital.css";
import "../../project.css";

function Arrow({ diagonal = false }: { diagonal?: boolean }) {
  return <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d={diagonal ? "M6 18 18 6M6 6h12v12" : "M4 12h15m-6-6 6 6-6 6"} /></svg>;
}

export default function OrbitalLanding({ project }: { project: DesignProject }) {
  const c = project.content;
  const [chapter, setChapter] = useState(0);
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState(false);
  const active = c.chapters[chapter];

  async function copyCommand() {
    try {
      await navigator.clipboard.writeText(c.closing.command!);
      setCopied(true);
      setCopyError(false);
    } catch { setCopyError(true); }
  }

  return <div className="orbital" {...appearanceProps(project)}>
    <a className="orb-skip" href="#main">Aller au contenu</a>
    <header className="orb-nav orb-wrap">
      <a className="orb-brand" href="#" aria-label={`${c.brand}, accueil`}><span className="orb-mark" aria-hidden="true">✳</span>{c.brand}</a>
      <nav aria-label="Navigation principale"><a href="#workflow">Comment ça marche</a><a href="#architecture">Le socle</a><a className="orb-nav-cta" href={c.primary.target}>{c.primary.label}<Arrow diagonal /></a></nav>
      <AccountLinks />
    </header>
    <main id="main">
      {c.notice && <p className="orb-notice orb-wrap">{c.notice}</p>}
      <section className="orb-hero orb-wrap" aria-labelledby="hero-title">
        <div className="orb-hero-copy">
          <p className="orb-eyebrow"><span />{c.eyebrow}</p>
          <h1 id="hero-title">{c.headline}<em>{c.accent}</em></h1>
          <p className="orb-intro">{c.description}</p>
          <div className="orb-actions"><a className="orb-button" href={c.primary.target}>{c.primary.label}<Arrow /></a><a className="orb-text-link" href={c.secondary.target}>{c.secondary.label}<Arrow diagonal /></a></div>
          <p className="orb-hero-note">Une base solide. Toute la place pour votre idée.</p>
        </div>
        <OrbitalScene colors={project.appearance?.colors} effects={project.effects} labels={c.scene_labels} />
        <div className="orb-hero-foot"><span>DE L’INTENTION À LA CRÉATION</span><span>SCROLLEZ POUR EXPLORER ↓</span></div>
      </section>
      <div className="orb-foundations"><div className="orb-wrap">{c.scene_labels.map((label, i) => <div key={label}><span>0{i + 1}</span>{label}<span aria-hidden="true">↗</span></div>)}</div></div>
      <section id="workflow" className="orb-workflow orb-wrap" aria-labelledby="workflow-title">
        <div className="orb-section-heading"><p className="orb-eyebrow">01 / LE CHEMIN</p><h2 id="workflow-title">Moins de friction.<br /><em>Plus de création.</em></h2></div>
        <div className="orb-workflow-grid">
          <div className="orb-steps" aria-label="Étapes du projet">{c.chapters.map((step, i) => <button key={step.title} className={chapter === i ? "is-active" : ""} onClick={() => setChapter(i)} aria-pressed={chapter === i} aria-controls="chapter-preview"><span className="orb-step-number">0{i + 1}</span><span><strong>{step.title}</strong><span className="orb-step-description">{step.description}</span></span><Arrow diagonal /></button>)}</div>
          <div id="chapter-preview" className="orb-preview" aria-live="polite">
            <div className="orb-preview-bar"><span><i /><i /><i /></span><span>{c.brand.toLowerCase()} / aperçu</span><span>0{chapter + 1}</span></div>
            <div className="orb-preview-content"><span className="orb-preview-kicker">{active.label}</span><div className="orb-mini-stack" aria-hidden="true"><span /><span /><span /></div><h3>{active.title}</h3><ul>{active.lines.map((line, i) => <li key={line}><span>0{i + 1}</span>{line}<span aria-hidden="true">↗</span></li>)}</ul></div>
            <div className="orb-preview-bottom"><span className="orb-status-dot" />UNE VUE DU POSSIBLE<span>↗</span></div>
          </div>
        </div>
      </section>
      <section id="architecture" className="orb-architecture" aria-labelledby="architecture-title"><div className="orb-wrap">
        <div className="orb-section-heading"><p className="orb-eyebrow">02 / LES FONDATIONS</p><h2 id="architecture-title">Le nécessaire est là.<br /><em>Le reste vous appartient.</em></h2></div>
        <div className="orb-feature-grid">{c.features.map((feature, i) => <article key={feature.title}><div className={`orb-feature-art orb-feature-art-${i % 3}`} aria-hidden="true"><span /><span /><span /></div><p className="orb-feature-index">0{i + 1} /</p><h3>{feature.title}</h3><p>{feature.description}</p></article>)}</div>
      </div></section>
      <section className="orb-faq orb-wrap" aria-labelledby="faq-title"><div><p className="orb-eyebrow">03 / EN TOUTE CLARTÉ</p><h2 id="faq-title">Les bonnes<br /><em>questions.</em></h2></div><div>{c.faq.map(item => <details key={item.question}><summary>{item.question}<span aria-hidden="true">+</span></summary><p>{item.answer}</p></details>)}</div></section>
      <section id="start" className="orb-closing orb-wrap" aria-labelledby="closing-title"><p className="orb-eyebrow">À VOUS DE JOUER</p><h2 id="closing-title">{c.closing.headline}</h2><p>{c.closing.description}</p>{c.closing.command ? <div className="orb-command"><code>{c.closing.command}</code><button onClick={copyCommand} aria-label="Copier la commande">{copied ? "Copié ✓" : "Copier ↗"}</button></div> : <a className="orb-button" href="#workflow">Explorer la démonstration<Arrow /></a>}<p className="orb-copy-status" role="status">{copyError ? "Copie indisponible : sélectionnez la commande ci-dessus." : copied ? "Commande copiée." : ""}</p></section>
    </main>
    <footer className="orb-footer orb-wrap"><a href="#" className="orb-brand"><span className="orb-mark" aria-hidden="true">✳</span>{c.brand}</a><p>{c.footer}</p><a href="#main">Retour en haut ↑</a></footer>
  </div>;
}
