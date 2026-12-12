import { useTranslation } from "react-i18next";
import { useEffect, useState } from "react";
import type { DesignAppearance, FontChoice } from "../../design/types";
import type { StyleOption } from "../../design/galleryTypes";
import { contrast, fonts } from "../../design/appearance";

function ColorInput({ label, value, onChange }: { label: string; value: string; onChange(value: string): void }) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  const valid = /^#[0-9a-f]{6}$/i.test(draft);
  return <div className="style-color"><label>{label}<input type="color" aria-label={label} value={value} onChange={event => { setDraft(event.target.value); onChange(event.target.value); }}/></label>
    <input className="style-hex" aria-label={`${label} HEX`} value={draft} maxLength={7} spellCheck={false} aria-invalid={!valid}
      onChange={event => { const next = event.target.value; setDraft(next); if (/^#[0-9a-f]{6}$/i.test(next)) onChange(next); }}
      onBlur={() => { if (!valid) setDraft(value); }} />
  </div>;
}

export default function StyleCustomizer({ style, value, onChange }: {
  style: StyleOption; value: DesignAppearance; onChange(value: DesignAppearance): void;
}) {
  const { t, i18n } = useTranslation();
  const slots = style.customization?.colors ?? [];
  const color = (key: string) => value.colors?.[key] ?? slots.find(s => s.key === key)?.default;
  const background = color("background"), text = color("text");
  const ratio = background && text ? contrast(background, text) : null;
  return <aside className="style-customizer" aria-label={t("fleet.design.customize")}>
    <div className="style-customizer-title"><h3>{t("fleet.design.customize")}</h3><button type="button" onClick={() => onChange({})}>{t("fleet.design.reset")}</button></div>
    <fieldset><legend>{t("fleet.design.colors")}</legend>{slots.map(slot => <ColorInput key={slot.key} label={i18n?.language?.startsWith("en") ? slot.label_en : slot.label} value={color(slot.key)!} onChange={next => onChange({ ...value, colors: { ...value.colors, [slot.key]: next } })}/>)}</fieldset>
    <fieldset><legend>{t("fleet.design.fonts")}</legend>{(["heading_font", "body_font"] as const).map(key => <label className="style-font" key={key}>{t(`fleet.design.${key}`)}
      <select value={value[key] ?? "default"} onChange={event => onChange({ ...value, [key]: event.target.value as FontChoice })}>
        <option value="default">{t("fleet.design.originalFont")}</option>
        {Object.keys(fonts).map(font => <option value={font} key={font}>{t(`fleet.design.font_${font}`)}</option>)}
      </select>
    </label>)}<p>{t("fleet.design.fontHelp")}</p></fieldset>
    {ratio !== null && <p className={ratio < 4.5 ? "style-contrast is-low" : "style-contrast"} role="status">{t("fleet.design.contrast")} {ratio.toFixed(1)}:1. {ratio < 4.5 ? t("fleet.design.lowContrast") : t("fleet.design.contrastHelp")}</p>}
    <p className="style-customizer-note">{t("fleet.design.liveHelp")}</p>
  </aside>;
}
