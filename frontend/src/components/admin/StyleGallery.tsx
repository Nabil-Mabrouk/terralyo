import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useTranslation } from "react-i18next";
import { apiFetch } from "../../api";
import { supportsStyle } from "../../design/StyleRenderer";
import type { DesignChoice, DesignPreview, StyleOption } from "../../design/galleryTypes";
import "./style-gallery.css";
import StyleCustomizer from "./StyleCustomizer";
import type { DesignAppearance } from "../../design/types";

interface Props {
  name: string;
  choice: DesignChoice;
  onChange(choice: DesignChoice): void;
  disabled?: boolean;
}

export default function StyleGallery({ name, choice, onChange, disabled }: Props) {
  const { t, i18n } = useTranslation();
  const english = i18n?.language?.startsWith("en");
  const [styles, setStyles] = useState<StyleOption[]>([]);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(true);
  const [retry, setRetry] = useState(0);
  const [candidate, setCandidate] = useState<StyleOption | null>(null);
  useEffect(() => {
    const abort = new AbortController();
    setLoading(true); setError(false);
    apiFetch("/api/fleet/design-catalog", { signal: abort.signal })
      .then(async response => {
        if (!response.ok) throw new Error("catalog unavailable");
        const data = await response.json();
        if (!Array.isArray(data)) throw new Error("invalid catalog");
        if (!abort.signal.aborted) setStyles(data);
      })
      .catch(() => { if (!abort.signal.aborted) setError(true); })
      .finally(() => { if (!abort.signal.aborted) setLoading(false); });
    return () => abort.abort();
  }, [retry]);

  return <section className="style-gallery" aria-labelledby="style-gallery-title">
    <div className="style-gallery-heading"><div><p className="style-overline">02 / {t("fleet.design.identity")}</p><h2 id="style-gallery-title">{t("fleet.design.title")}</h2><p>{t("fleet.design.intro")}</p></div><span className="style-current">{t("fleet.design.selected")}: {styles.find(s => s.id === choice.style && s.version === choice.version)?.name ?? (choice.style === "legacy" ? t("fleet.design.classic") : choice.style)}</span></div>
    <label className="style-description-label">{t("fleet.design.descriptionLabel")}<textarea value={choice.description} maxLength={600} rows={2} placeholder={t("fleet.design.descriptionPlaceholder")} disabled={disabled} onChange={event => onChange({ ...choice, description: event.target.value })} /><span>{t("fleet.design.descriptionHelp")}</span></label>
    {loading && <p role="status">{t("fleet.design.loading")}</p>}
    {error && <div role="alert" className="style-error">{t("fleet.design.catalogError")} <button type="button" onClick={() => setRetry(v => v + 1)}>{t("fleet.design.retry")}</button></div>}
    {!loading && !error && styles.length === 0 && <p role="status">{t("fleet.design.empty")}</p>}
    <div className="style-cards">{!loading && !error && styles.map(style => {
      const selected = choice.style === style.id && choice.version === style.version;
      const supported = supportsStyle(style.id, style.version);
      const title = english ? style.name_en ?? style.name : style.name;
      return <article className={`style-card${selected ? " is-selected" : ""}`} key={`${style.id}@${style.version}`}>
        <button type="button" className="style-card-image" disabled={disabled || !supported} onClick={() => setCandidate(style)} aria-label={`${t("fleet.design.preview")} ${title}`}><img src={style.thumbnail} alt="" loading="lazy" /><span>{t("fleet.design.preview")} ↗</span></button>
        <div className="style-card-body"><div className="style-card-title"><h3>{title}</h3>{selected && <span className="style-selected">✓ {t("fleet.design.selected")}</span>}</div><p>{english ? style.description_en ?? style.description : style.description}</p><div className="style-card-bottom"><span>{style.effects.includes("enhanced") ? t("fleet.design.interactive") : t("fleet.design.static")}</span><button type="button" disabled={disabled || !supported} onClick={() => setCandidate(style)}>{t("fleet.design.explore")} →</button></div>{!supported && <p role="status">{t("fleet.design.updateRequired")}</p>}</div>
      </article>;
    })}</div>
    {candidate && <StylePreviewModal style={candidate} name={name} current={choice} onClose={() => setCandidate(null)} onChoose={next => { onChange(next); setCandidate(null); }} />}
  </section>;
}

export function StylePreviewModal({ style, name, current, onClose, onChoose }: {
  style: StyleOption; name: string; current: DesignChoice;
  onClose(): void; onChoose(choice: DesignChoice): void;
}) {
  const { t, i18n } = useTranslation();
  const title = i18n?.language?.startsWith("en") ? style.name_en ?? style.name : style.name;
  const dialog = useRef<HTMLDialogElement>(null);
  const frame = useRef<HTMLIFrameElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const [effects, setEffects] = useState<DesignChoice["effects"]>(current.style === style.id ? current.effects : style.default_effects);
  const [appearance, setAppearance] = useState<DesignAppearance>(current.style === style.id && current.version === style.version ? current.appearance ?? {} : {});
  const [device, setDevice] = useState<"desktop" | "mobile">("desktop");
  const [payload, setPayload] = useState<DesignPreview | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [size, setSize] = useState({ width: 1100, height: 600 });
  const [frameReady, setFrameReady] = useState(false);
  const previewError = t("fleet.design.previewError");
  const targetWidth = device === "mobile" ? 390 : 1280;
  const scale = Math.min(1, size.width / targetWidth);

  useEffect(() => { const element = dialog.current!; element.showModal(); return () => element.close(); }, []);
  useEffect(() => {
    const element = stage.current!;
    const update = () => setSize({ width: Math.max(1, element.clientWidth), height: Math.max(1, element.clientHeight) });
    update(); const observer = new ResizeObserver(update); observer.observe(element);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    const abort = new AbortController();
    setPayload(null); setError("");
    apiFetch("/api/fleet/design-preview", {
      method: "POST", signal: abort.signal, headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: name || "mon-projet", design: { style: style.id, version: style.version, effects, description: current.description } }),
    }).then(async response => {
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : previewError);
      if (!abort.signal.aborted) setPayload(data);
    }).catch(() => { if (!abort.signal.aborted) setError(previewError); });
    return () => abort.abort();
  }, [style.id, style.version, effects, name, current.description, retry, previewError]);

  useEffect(() => {
    function receive(event: MessageEvent) {
      if (event.origin === window.location.origin && event.source === frame.current?.contentWindow && event.data?.type === "gitsky:preview-ready") setFrameReady(true);
    }
    window.addEventListener("message", receive);
    return () => window.removeEventListener("message", receive);
  }, []);
  useEffect(() => {
    if (payload && frameReady) frame.current?.contentWindow?.postMessage({ type: "gitsky:design-preview", payload: { ...payload, design: { ...payload.design, appearance } } }, window.location.origin);
  }, [payload, frameReady, appearance]);

  return createPortal(<dialog ref={dialog} className="style-modal" aria-labelledby="style-preview-title" onCancel={event => { event.preventDefault(); onClose(); }}>
    <div className="style-modal-header"><div><p className="style-overline">{t("fleet.design.preview")}</p><h2 id="style-preview-title">{title}<span>v{style.version}</span></h2></div><div className="style-device-controls" aria-label={t("fleet.design.device")}><button type="button" aria-pressed={device === "desktop"} onClick={() => setDevice("desktop")}>{t("fleet.design.desktop")}</button><button type="button" aria-pressed={device === "mobile"} onClick={() => setDevice("mobile")}>{t("fleet.design.mobile")}</button></div><button type="button" className="style-close" aria-label={t("fleet.design.close")} onClick={onClose}>×</button></div>
    <div className="style-modal-toolbar"><p>{name || "mon-projet"} <span>· {t("fleet.design.previewHint")}</span></p><label>{t("fleet.design.effects")}<select value={effects} onChange={event => setEffects(event.target.value as DesignChoice["effects"])}>{style.effects.map(effect => <option key={effect} value={effect}>{t(`fleet.design.${effect}`)}</option>)}</select></label></div>
    <div className="style-editor"><StyleCustomizer style={style} value={appearance} onChange={setAppearance}/>
    <div ref={stage} className="style-preview-stage">
      <div className="style-preview-viewport" style={{ width: targetWidth * scale, height: size.height }}>
        <iframe ref={frame} title={`${t("fleet.design.preview")} ${title}`} src="/design-preview" style={{ width: targetWidth, height: size.height / scale, transform: `scale(${scale})`, visibility: payload ? "visible" : "hidden" }} />
      </div>
      {!payload && <div className="style-preview-status">{error ? <div role="alert"><p>{error}</p><button type="button" onClick={() => setRetry(v => v + 1)}>{t("fleet.design.retry")}</button></div> : <p role="status">{t("fleet.design.loadingPreview")}</p>}</div>}
    </div></div>
    <div className="style-modal-footer"><p>{t("fleet.design.chooseHint")}</p><button type="button" className="style-choose" disabled={!payload || payload.design.effects !== effects || !frameReady || Boolean(error)} onClick={() => onChoose({ style: style.id, version: style.version, effects, description: current.description, ...(Object.keys(appearance).length ? { appearance } : {}) })}>{t("fleet.design.choose")} {title} <span>→</span></button></div>
  </dialog>, document.body);
}
