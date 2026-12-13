import { useEffect, useRef, useState } from "react";
import type { LandingBlock } from "../../components/blocks/types";
import type { TownScene } from "./townScene";
import "./immersive.css";

// Récit de la landing : le hero puis cinq étapes, en HTML, défilent devant
// une illustration 3D (townScene) qui se construit avec le défilement.
// La promesse, les explications et l'action restent du texte ; la 3D est
// décorative (aria-hidden) et retombe sur une vraie capture du studio si
// WebGL manque.

interface Chapter {
  step: string;
  title: string;
  body: string;
}

export const CHAPTERS: Chapter[] = [
  {
    step: "Le sol",
    title: "D’abord le terrain",
    body: "Relief, côte, emprise du village. Chaque étape de la construction est une révision réelle du monde, publiée dès qu’elle est validée, et le navigateur l’applique sans recharger la scène.",
  },
  {
    step: "Les volumes",
    title: "Les rues, puis les volumes",
    body: "Les rues se tracent, les bâtiments montent en volumes simples. Vous suivez la construction objet par objet, et pouvez revenir à n’importe quelle révision.",
  },
  {
    step: "Les matières",
    title: "Toits, façades, végétation",
    body: "Des générateurs paramétriques exécutés dans Blender remplacent les volumes : toitures, matériaux, mobilier, arbres. Chaque élément est versionné et réemployé d’un monde à l’autre.",
  },
  {
    step: "La lumière",
    title: "Un ciel, puis un contrôle",
    body: "Ciel physique, niveaux de détail, puis une vérification sur de vraies captures : un arbre qui traverse une façade ou une porte bloquée est corrigé localement, sans tout reconstruire.",
  },
  {
    step: "Jouable",
    title: "Et l’on y marche",
    body: "La version stable se parcourt à hauteur d’yeux, au clavier ou à la manette : portes, objets, sons spatialisés, sauvegardes. Les travaux en cours ne la modifient jamais pendant que vous jouez.",
  },
];

const PANELS = CHAPTERS.length + 1;

function media(query: string): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia(query).matches;
}

export default function ImmersiveStory({ block, fallbackImage }: { block: LandingBlock; fallbackImage?: string }) {
  const rootRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [mode, setMode] = useState<"loading" | "live" | "static">("loading");
  const [active, setActive] = useState(0);

  useEffect(() => {
    const root = rootRef.current;
    const canvas = canvasRef.current;
    if (!root || !canvas) return;
    const reducedMotion = media("(prefers-reduced-motion: reduce)");
    const lowPower = media("(max-width: 760px)") || media("(pointer: coarse)");
    const saveData = Boolean((navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData);

    let scene: TownScene | null = null;
    let disposed = false;
    let visible = true;
    let frame = 0;

    const progress = () => {
      const rect = root.getBoundingClientRect();
      const span = rect.height - window.innerHeight;
      return span > 0 ? Math.min(1, Math.max(0, -rect.top / span)) : 0;
    };
    const update = () => {
      frame = 0;
      const p = progress();
      const idx = Math.round(p * (PANELS - 1));
      setActive(idx);
      // mouvement réduit : pas de vol de caméra, un plan fixe par étape
      scene?.setProgress(reducedMotion ? idx / (PANELS - 1) : p);
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(update);
    };
    const onResize = () => {
      const stage = canvas.parentElement;
      if (stage && scene) scene.resize(stage.clientWidth, stage.clientHeight);
      onScroll();
    };
    const onPointer = (e: PointerEvent) => {
      scene?.setPointer((e.clientX / window.innerWidth) * 2 - 1, (e.clientY / window.innerHeight) * 2 - 1);
    };
    const syncRunning = () => {
      if (!scene) return;
      if (visible && document.visibilityState === "visible") scene.start();
      else scene.stop();
    };

    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onResize);
    window.addEventListener("pointermove", onPointer, { passive: true });
    document.addEventListener("visibilitychange", syncRunning);
    const io = typeof IntersectionObserver === "function"
      ? new IntersectionObserver(([entry]) => {
          visible = entry.isIntersecting;
          syncRunning();
        })
      : null;
    io?.observe(root);
    update();

    if (saveData) {
      setMode("static");
    } else {
      import("./townScene")
        .then(({ createTownScene }) => {
          if (disposed) return;
          try {
            scene = createTownScene(canvas, { reducedMotion, lowPower });
          } catch {
            setMode("static");
            return;
          }
          canvas.addEventListener("webglcontextlost", (e) => {
            e.preventDefault();
            scene?.stop();
            setMode("static");
          });
          onResize();
          scene.setProgress(reducedMotion ? Math.round(progress() * (PANELS - 1)) / (PANELS - 1) : progress());
          syncRunning();
          setMode("live");
        })
        .catch(() => setMode("static"));
    }

    return () => {
      disposed = true;
      if (frame) cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onResize);
      window.removeEventListener("pointermove", onPointer);
      document.removeEventListener("visibilitychange", syncRunning);
      io?.disconnect();
      scene?.dispose();
      scene = null;
    };
  }, []);

  return (
    <div className={`wf-story wf-story--${mode}`} ref={rootRef} style={{ ["--wf-panels" as string]: PANELS }}>
      <div className="wf-stage" aria-hidden="true">
        <canvas ref={canvasRef} className="wf-canvas" />
        {mode === "static" && fallbackImage && (
          <img className="wf-fallback" src={fallbackImage} alt="" />
        )}
        <div className="wf-shade" />
        <ol className="wf-rail">
          {["Le plan", ...CHAPTERS.map((c) => c.step)].map((label, i) => (
            <li key={label} className={i === active ? "is-active" : i < active ? "is-done" : undefined}>
              <span>{label}</span>
            </li>
          ))}
        </ol>
        <p className="wf-note">Illustration calculée en direct dans votre navigateur</p>
      </div>

      <div className="wf-panels">
        <header className="wf-panel wf-panel--hero">
          <div className="wf-hero">
            {block.badge && <p className="wf-badge">{block.badge}</p>}
            <h1>{block.headline}</h1>
            {block.subhead && <p className="wf-lede">{block.subhead}</p>}
            {block.cta_primary && (
              <a className="wf-cta" href={block.cta_primary.target}>
                {block.cta_primary.label}
              </a>
            )}
          </div>
          <a className="wf-scroll" href="#wf-etape-1">
            Faites défiler : le monde se construit
          </a>
        </header>
        {CHAPTERS.map((ch, i) => (
          <div className={`wf-panel wf-panel--${i % 2 ? "right" : "left"}`} key={ch.step} id={`wf-etape-${i + 1}`}>
            <div className="wf-card">
              <p className="wf-step">
                <span>{String(i + 1).padStart(2, "0")}</span> {ch.step}
              </p>
              <h2>{ch.title}</h2>
              <p>{ch.body}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
