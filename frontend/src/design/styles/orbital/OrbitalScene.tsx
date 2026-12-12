import { useEffect, useRef, useState } from "react";
import type { SceneController } from "./scene";

export default function OrbitalScene({ colors, effects, labels }: { colors?: Record<string, string>; effects: "essential" | "enhanced"; labels: [string, string, string] }) {
  const host = useRef<HTMLDivElement>(null);
  const controller = useRef<SceneController | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [paused, setPaused] = useState(false);
  const [ready, setReady] = useState(false);
  const [reduced, setReduced] = useState(false);

  useEffect(() => {
    const preference = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReduced(preference.matches);
    const change = () => setReduced(preference.matches);
    preference.addEventListener("change", change);
    return () => preference.removeEventListener("change", change);
  }, []);

  useEffect(() => {
    const element = host.current;
    if (!element || effects !== "enhanced" || reduced || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let disposed = false;
    let scene: SceneController | undefined;
    let observer: IntersectionObserver | undefined;
    const load = async () => {
      try {
        const { createScene } = await import("./scene");
        if (disposed) return;
        scene = createScene(element, () => { if (!disposed) setReady(false); });
        controller.current = scene;
        setReady(true);
      } catch { if (!disposed) setReady(false); }
    };
    if (typeof IntersectionObserver !== "undefined") {
      observer = new IntersectionObserver(entries => {
        if (entries.some(e => e.isIntersecting)) { observer?.disconnect(); void load(); }
      }, { rootMargin: "100px" });
      observer.observe(element);
    } else { void load(); }
    return () => { disposed = true; observer?.disconnect(); scene?.dispose(); controller.current = null; setReady(false); };
  }, [effects, reduced]);

  useEffect(() => { controller.current?.setExpanded(expanded); }, [expanded, ready]);
  useEffect(() => { controller.current?.setPaused(paused); }, [paused, ready]);

  useEffect(() => { controller.current?.setPalette?.(colors ?? {}); }, [colors, ready]);

  return <div className={`orb-scene${ready ? " is-ready" : ""}${expanded ? " is-expanded" : ""}`}>
    <div className="orb-scene-meta"><span>FIG. 01 — UNE IDÉE PREND FORME</span><span>{ready ? "LIVE / 3D" : "VUE STATIQUE"}</span></div>
    <div className="orb-scene-glow" aria-hidden="true" />
    <div className="orb-scene-fallback" aria-hidden="true"><div className="orb-sculpture"><div /><div /><div /></div><span className="orb-orbit-ring" /></div>
    <div ref={host} className="orb-canvas" aria-hidden="true" />
    <div className="orb-scene-labels" aria-hidden="true">{labels.map((label, i) => <span key={label}><i />{label}<small>0{i + 1}</small></span>)}</div>
    <div className="orb-scene-controls"><button onClick={() => setExpanded(v => !v)} aria-pressed={expanded}><span aria-hidden="true">{expanded ? "−" : "+"}</span>{expanded ? "Assembler" : "Déployer"} la structure</button>{ready && <button onClick={() => setPaused(v => !v)} aria-pressed={paused}>{paused ? "Reprendre" : "Pause"}</button>}</div>
  </div>;
}
