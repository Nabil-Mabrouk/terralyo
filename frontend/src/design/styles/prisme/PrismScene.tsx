import { useEffect, useRef, useState } from "react";
import type { SceneController } from "./scene";

export default function PrismScene({ colors, effects }: { colors?: Record<string, string>; effects: "essential" | "enhanced" }) {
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

  return <div className={`prism-scene${ready ? " is-ready" : ""}${expanded ? " is-open" : ""}`}>
    <div className="prism-scene-status">{ready ? "LUMIÈRE / 3D" : "ÉTUDE DE LUMIÈRE / STATIQUE"}</div>
    <div className="prism-fallback" aria-hidden="true"><div><i/><i/><i/></div></div>
    <div ref={host} className="prism-canvas" aria-hidden="true" />
    <div className="prism-scene-controls"><button onClick={() => setExpanded(v => !v)} aria-pressed={expanded}>{expanded ? "Resserrer le ruban" : "Ouvrir le ruban"}</button>{ready && <button onClick={() => setPaused(v => !v)} aria-pressed={paused}>{paused ? "Reprendre" : "Pause"}</button>}</div>
  </div>;
}
