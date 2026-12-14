// M6 — real place: address search and choice, provenance and attribution display.
// The point is never chosen for the user: every candidate needs an explicit click.

import { useRef, useState, type FormEvent } from "react";
import { WFApiError, wfApi, type GeoCandidate, type GeocodeResult, type GeoLocation, type PlaceStyle } from "../api/client";

export const CLASSIFICATION_LABEL: Record<string, string> = {
  observed: "mesuré",
  derived: "dérivé",
  estimated: "estimé",
  fictional: "fictif",
  unknown: "inconnu",
};

const FIELD_LABEL: Record<string, string> = {
  footprint: "Emprise",
  height_m: "Hauteur",
  base_altitude_m: "Altitude au sol",
  roof_shape: "Forme du toit",
  roof_height_m: "Hauteur de toiture",
  wall_material: "Matériau des murs",
  roof_material: "Matériau du toit",
  floors: "Étages",
  facade: "Façade",
  elevation: "Relief",
  ground_appearance: "Aspect du sol",
  centerline: "Axe",
  width_m: "Largeur",
  surface: "Chaussée",
  position: "Position",
};

export interface ProvenanceRecord {
  field: string;
  classification: string;
  source_id: string | null;
  source_feature_id: string | null;
  method: string;
}

export function ProvenanceList({ records }: { records: ProvenanceRecord[] }) {
  return (
    <ul className="wf-prov" data-testid="wf-provenance">
      {records.map((p) => (
        <li key={p.field}>
          <span className={`wf-prov-chip wf-prov-${p.classification}`}>
            {CLASSIFICATION_LABEL[p.classification] ?? p.classification}
          </span>
          <span>
            <strong>{FIELD_LABEL[p.field] ?? p.field}</strong> — {p.method}
            {p.source_feature_id && <span className="wf-mono wf-muted"> · {p.source_feature_id}</span>}
          </span>
        </li>
      ))}
    </ul>
  );
}

interface WorldProvenance {
  mode?: string;
  status?: string;
  attribution?: string[];
  limits?: string[];
  unavailable?: { layer?: string; reason?: string; fallback?: string }[];
  aoi?: { radius_m?: number; size_m?: number; crs?: string; origin?: { h?: number | null } };
}

export function RealPlacePanel({ provenance }: { provenance: WorldProvenance }) {
  const attribution = provenance.attribution ?? [];
  const aoi = provenance.aoi;
  return (
    <div className="wf-real-place" data-testid="wf-real-place">
      <p className="wf-small">
        <strong>Lieu réel</strong>
        {aoi?.size_m ? ` — carré de ${aoi.size_m} m (rayon ${aoi.radius_m} m), ${aoi.crs}` : ""}
        {typeof aoi?.origin?.h === "number" ? `, altitude ${aoi.origin.h.toFixed(1)} m (NGF-IGN69)` : ""}
      </p>
      {attribution.length === 0 ? (
        <p className="wf-muted wf-small">Acquisition des données en cours…</p>
      ) : (
        <ul className="wf-attribution wf-small" aria-label="Sources et attribution">
          {attribution.map((line) => <li key={line}>{line}</li>)}
        </ul>
      )}
      {(provenance.unavailable ?? []).map((u) => (
        <p key={u.layer} className="wf-small wf-warn" role="status">
          Source indisponible ({u.layer}) : {u.reason}
          {u.fallback === "flat_terrain" ? " — terrain plat estimé à la place." : ""}
        </p>
      ))}
      <p className="wf-small wf-muted">
        Légende : <span className="wf-prov-chip wf-prov-observed">mesuré</span>{" "}
        <span className="wf-prov-chip wf-prov-derived">dérivé</span>{" "}
        <span className="wf-prov-chip wf-prov-estimated">estimé</span>{" "}
        <span className="wf-prov-chip wf-prov-fictional">fictif</span>
      </p>
      {provenance.limits && (
        <details className="wf-small">
          <summary>Limites de fidélité</summary>
          <ul>{provenance.limits.map((l) => <li key={l}>{l}</li>)}</ul>
        </details>
      )}
    </div>
  );
}

const RADIUS_DEFAULT = 50;
const RADIUS_MAX = 200;

export function AddressCreate({ onCreated }: { onCreated: (worldId: string) => void }) {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<GeocodeResult | null>(null);
  const [chosen, setChosen] = useState<GeoCandidate | null>(null);
  const [radius, setRadius] = useState(RADIUS_DEFAULT);
  const [style, setStyle] = useState<PlaceStyle>("stylized");
  const [searching, setSearching] = useState(false);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [manual, setManual] = useState<{ lon: string; lat: string } | null>(null);
  const intentKey = useRef(crypto.randomUUID());

  async function search(event: FormEvent) {
    event.preventDefault();
    if (query.trim().length < 3) return;
    setSearching(true);
    setError(null);
    setChosen(null);
    try {
      setResult(await wfApi.geocode(query.trim()));
    } catch (e) {
      setResult(null);
      if (e instanceof WFApiError && e.code === "geo_unavailable") {
        setError("Le service de géocodage ne répond pas. Vous pouvez saisir les coordonnées du point.");
        setManual({ lon: "", lat: "" });
      } else {
        setError(e instanceof WFApiError ? e.message : String(e));
      }
    } finally {
      setSearching(false);
    }
  }

  const manualLocation: GeoLocation | null = manual && manual.lon && manual.lat
    && Number.isFinite(Number(manual.lon)) && Number.isFinite(Number(manual.lat))
    ? { longitude: Number(manual.lon), latitude: Number(manual.lat), source_id: "manual-point" }
    : null;
  const location = chosen?.location ?? manualLocation;
  const name = chosen?.label ?? (manualLocation ? `Point ${manual?.lat}, ${manual?.lon}` : "");

  async function create() {
    if (!location) return;
    setCreating(true);
    setError(null);
    try {
      const created = await wfApi.createAddressWorld(location, radius, name, intentKey.current, style);
      intentKey.current = crypto.randomUUID();
      onCreated(created.world_id);
    } catch (e) {
      setError(e instanceof WFApiError ? `${e.message} (${e.code})` : String(e));
    } finally {
      setCreating(false);
    }
  }

  return (
    <div className="wf-create" data-testid="wf-address">
      <form className="wf-address-search" onSubmit={search}>
        <label htmlFor="wf-address-q">Adresse en France métropolitaine</label>
        <div className="wf-create-row">
          <input id="wf-address-q" type="search" value={query} maxLength={200} autoComplete="off"
            placeholder="12 place du Capitole, Toulouse" onChange={(e) => setQuery(e.target.value)} />
          <button className="wf-button" type="submit" disabled={searching || query.trim().length < 3}>
            {searching ? "Recherche…" : "Chercher"}
          </button>
        </div>
      </form>
      {result && (
        <fieldset className="wf-candidates">
          <legend>Choisissez le point{result.ambiguous ? " — plusieurs lieux possibles" : ""}</legend>
          {result.ambiguous && result.ambiguity_reasons.length > 0 && (
            <p className="wf-small wf-warn" role="status">{result.ambiguity_reasons.join(" ; ")}</p>
          )}
          {result.candidates.length === 0 && <p className="wf-muted">Aucun résultat.</p>}
          {result.candidates.map((c) => (
            <label key={`${c.label}-${c.location.longitude}-${c.location.latitude}`}
              className={`wf-candidate${c.covered ? "" : " wf-candidate-off"}`}>
              <input type="radio" name="wf-candidate" disabled={!c.covered}
                checked={chosen === c} onChange={() => {
                  setChosen(c);
                  setManual(null);
                  if (c.suggested_radius_m) setRadius(c.suggested_radius_m);
                }} />
              <span>
                <strong>{c.label}</strong>
                <span className="wf-small wf-muted">
                  {" "}· {c.precision_note}
                  {c.context ? ` · ${c.context}` : ""}
                  {!c.covered ? " · hors couverture (France métropolitaine uniquement)" : ""}
                </span>
              </span>
            </label>
          ))}
          <p className="wf-small wf-muted">Source : {result.attribution}</p>
        </fieldset>
      )}
      {manual && (
        <div className="wf-create-row wf-manual">
          <label>Longitude <input inputMode="decimal" value={manual.lon}
            onChange={(e) => setManual({ ...manual, lon: e.target.value })} /></label>
          <label>Latitude <input inputMode="decimal" value={manual.lat}
            onChange={(e) => setManual({ ...manual, lat: e.target.value })} /></label>
        </div>
      )}
      <fieldset className="wf-style" data-testid="wf-place-style">
        <legend>Rendu</legend>
        <label>
          <input type="radio" name="wf-place-style" checked={style === "stylized"}
            onChange={() => setStyle("stylized")} />
          Stylisé (jeu) <span className="wf-small wf-muted">— tracé mesuré, dessin coloré</span>
        </label>
        <label>
          <input type="radio" name="wf-place-style" checked={style === "photo"}
            onChange={() => setStyle("photo")} />
          Photo aérienne <span className="wf-small wf-muted">— sol et toits photographiés</span>
        </label>
      </fieldset>
      <div className="wf-create-row">
        <label className="wf-radius">
          Rayon : {radius} m
          <input type="range" min={10} max={RADIUS_MAX} step={5} value={radius}
            onChange={(e) => setRadius(Number(e.target.value))} />
          <span className="wf-small wf-muted">
            zone de {2 * (radius + 10)} m de côté (marge de 10 m comprise)
            {chosen?.suggested_radius_m ? ` · ${chosen.suggested_radius_m} m proposés pour cette place` : ""}
            {radius > 100 ? " · grande zone : construction plus longue" : ""}
          </span>
        </label>
        <button className="wf-button" type="button" disabled={!location || creating} onClick={() => void create()}>
          {creating ? "Création…" : "Construire ce lieu"}
        </button>
      </div>
      <p className="wf-small wf-muted">
        Relief, voies et bâtiments mesurés par l'IGN (Licence Ouverte 2.0). Volumes et hauteurs de toit
        fidèles ; matériaux connus pour les logements seulement ; fenêtres disposées sans relevé des
        façades. Budget IA : 0 USD.
      </p>
      {error && <p className="wf-error" role="alert">{error}</p>}
    </div>
  );
}
