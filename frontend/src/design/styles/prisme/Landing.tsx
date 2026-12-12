import { appearanceProps } from "../../appearance";
import type { DesignProject } from "../../types";
import AccountLinks from "../../AccountLinks";
import PrismScene from "./PrismScene";
import "./prisme.css";
import "../../project.css";

export default function PrismeLanding({ project }: { project: DesignProject }) {
  const c = project.content;
  return <div className="prisme" {...appearanceProps(project)}><a className="prism-skip" href="#main">Aller au contenu</a>
    <header className="prism-nav prism-wrap"><a className="prism-brand" href="#main"><span aria-hidden="true">◈</span>{c.brand}</a><nav aria-label="Navigation principale"><a href="#architecture">Les principes</a><a href={c.primary.target}>{c.primary.label} ↗</a></nav><AccountLinks /></header>
    <main id="main">
      {c.notice && <p className="prism-notice prism-wrap">{c.notice}</p>}
      <section className="prism-hero" aria-labelledby="prism-title"><div className="prism-hero-copy prism-wrap"><p className="prism-kicker"><span/>{c.eyebrow}</p><h1 id="prism-title">{c.headline}<em>{c.accent}</em></h1><p className="prism-intro">{c.description}</p><div className="prism-actions"><a className="prism-button" href={c.primary.target}>{c.primary.label} ↗</a><a href={c.secondary.target}>{c.secondary.label} ↓</a></div></div><PrismScene colors={project.appearance?.colors} effects={project.effects}/><div className="prism-caption prism-wrap">{c.scene_labels.map((label,i)=><span key={label}><b>0{i+1}</b>{label}</span>)}</div></section>
      <section id="workflow" className="prism-workflow prism-wrap" aria-labelledby="prism-workflow-title"><p className="prism-kicker">01 / TRAJECTOIRE</p><h2 id="prism-workflow-title">Une perspective.<br/><em>De nouvelles possibilités.</em></h2><div className="prism-chapters">{c.chapters.map((chapter,i)=><article key={chapter.title}><span className="prism-node">0{i+1}</span><p className="prism-kicker">{chapter.label}</p><h3>{chapter.title}</h3><p>{chapter.description}</p><ul>{chapter.lines.map(line=><li key={line}>{line}</li>)}</ul></article>)}</div></section>
      <section id="architecture" className="prism-principles prism-wrap" aria-labelledby="prism-principles-title"><div><p className="prism-kicker">02 / POINTS D’APPUI</p><h2 id="prism-principles-title">Voir plus loin.<br/><em>Partir de l’essentiel.</em></h2></div><div>{c.features.map((feature,i)=><article key={feature.title}><span aria-hidden="true">{['◌','⌁','✧'][i%3]}</span><div><h3>{feature.title}</h3><p>{feature.description}</p></div></article>)}</div></section>
      <section className="prism-faq prism-wrap" aria-labelledby="prism-faq-title"><p className="prism-kicker">03 / EN CLAIR</p><h2 id="prism-faq-title">Quelques réponses.</h2>{c.faq.map(item=><details key={item.question}><summary>{item.question}<span aria-hidden="true">+</span></summary><p>{item.answer}</p></details>)}</section>
      <section id="start" className="prism-closing prism-wrap"><span aria-hidden="true">✧</span><h2>{c.closing.headline}</h2><p>{c.closing.description}</p>{c.closing.command && <pre><code>{c.closing.command}</code></pre>}<a className="prism-button" href={c.secondary.target}>{c.secondary.label} ↗</a></section>
    </main><footer className="prism-footer prism-wrap"><a href="#main" className="prism-brand">{c.brand} ↑</a><p>{c.footer}</p></footer>
  </div>;
}
