// M7 — agent runtime in the studio: who reads the prompt (local rules, free,
// or a proxy model under a cap the user sets), and what was understood.
import { useEffect, useState } from "react";

import { wfApi, type AIStatus, type Brief } from "../api/client";

export const DEMO = "__demo__";
export const LOCAL = "__local__";

const ROOF: Record<string, string> = { gable: "à deux pans", flat: "plats", mixed: "mélangés" };
const TIME: Record<string, string> = { morning: "matin", afternoon: "après-midi", sunset: "coucher du soleil" };
const COLOUR: Record<string, string> = { ochre: "ocre", cream: "crème", rose: "rose", grey: "gris", brick: "brique" };

export interface InterpretChoice {
  interpreter: string; // DEMO | LOCAL | model id
  maximum: string; // USD cap for a model
}

export function InterpreterPicker({ value, onChange }: {
  value: InterpretChoice; onChange: (v: InterpretChoice) => void;
}) {
  const [status, setStatus] = useState<AIStatus | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    wfApi.aiStatus().then(setStatus).catch(() => setFailed(true));
  }, []);
  const priced = status?.models.filter((m) => m.priced) ?? [];
  const unpriced = status?.models.filter((m) => !m.priced) ?? [];
  const paid = value.interpreter !== DEMO && value.interpreter !== LOCAL;
  const cap = Number(value.maximum);
  const max = Number(status?.run_budget_max ?? "0");
  return (
    <div className="wf-interpreter" data-testid="wf-interpreter">
      <label htmlFor="wf-interpreter">Interprétation du prompt</label>
      <select id="wf-interpreter" value={value.interpreter}
        onChange={(e) => onChange({ ...value, interpreter: e.target.value })}>
        <option value={LOCAL}>Locale — mots-clés, gratuite</option>
        {priced.map((m) => (
          <option key={m.id} value={m.id}>{m.id} — modèle payant, plafonné</option>
        ))}
        <option value={DEMO}>Aucune — bloc de démonstration (M1)</option>
      </select>
      {paid && (
        <label className="wf-cap">
          Plafond pour ce monde (USD)
          <input type="number" min="0.01" max={max || undefined} step="0.01" value={value.maximum}
            onChange={(e) => onChange({ ...value, maximum: e.target.value })} />
        </label>
      )}
      <p className="wf-small wf-muted">
        {value.interpreter === DEMO && "Le prompt n'est pas lu : bloc fixe de 5 bâtiments."}
        {value.interpreter === LOCAL && "Lecture par mots-clés, sans IA ni coût. Ce qui n'est pas géré est listé."}
        {paid && (
          <>
            Appel via le llm-proxy, budget réservé avant l'appel, au plus 3 appels (1 + 2 réparations).
            {Number.isFinite(cap) && cap > 0 && cap <= max
              ? ` Dépense maximale : ${cap.toFixed(2)} USD.`
              : ` Plafond requis entre 0,01 et ${max} USD.`}
            {status?.key?.max_budget != null &&
              ` Jeton du projet : ${status.key.spend ?? 0} / ${status.key.max_budget} USD consommés.`}
          </>
        )}
      </p>
      {status && !status.configured && (
        <p className="wf-small wf-muted">IA externe non configurée : interprétation locale uniquement.</p>
      )}
      {status?.configured && status.reachable === false && (
        <p className="wf-small wf-warn">{status.message}</p>
      )}
      {unpriced.length > 0 && (
        <p className="wf-small wf-muted">
          Sans tarif publié par le proxy, donc refusés : {unpriced.map((m) => m.id).join(", ")}.
        </p>
      )}
      {failed && <p className="wf-small wf-muted">État de l'IA indisponible : interprétation locale.</p>}
    </div>
  );
}

export function validChoice(choice: InterpretChoice, max: number = Infinity): boolean {
  if (choice.interpreter === DEMO || choice.interpreter === LOCAL) return true;
  const cap = Number(choice.maximum);
  return Number.isFinite(cap) && cap > 0 && cap <= max;
}

interface BriefRecord {
  interpreted?: boolean;
  summary?: string;
  brief?: Brief;
  interpreter?: { provider: string; model: string; paid: boolean };
  attempts?: { step: string; ok: boolean; error?: string }[];
}

/** What the agent understood. Refetches the world while the brief is pending. */
export function BriefPanel({ worldId, initial, refreshKey }: {
  worldId: string; initial: Record<string, unknown>; refreshKey: unknown;
}) {
  const [record, setRecord] = useState<BriefRecord>(initial as BriefRecord);
  useEffect(() => {
    if (record.interpreted) return;
    wfApi.getWorld(worldId).then((w) => setRecord(w.brief as BriefRecord)).catch(() => undefined);
  }, [worldId, refreshKey, record.interpreted]);
  if (!record.interpreted || !record.brief) {
    return <div className="wf-brief" data-testid="wf-brief"><p className="wf-muted wf-small">Interprétation du prompt en cours…</p></div>;
  }
  const b = record.brief;
  const who = record.interpreter;
  return (
    <div className="wf-brief" data-testid="wf-brief">
      <p><strong>Brief</strong> — {b.summary}</p>
      <dl className="wf-small">
        <dt>Lu par</dt>
        <dd>
          {who?.paid ? `${who.model} (llm-proxy, payant)` : "interprète local (gratuit)"}
          {record.attempts && record.attempts.length > 1 && ` · ${record.attempts.length} essais`}
        </dd>
        <dt>Bâtiments</dt><dd>{b.building_count}, {b.floors.min === b.floors.max ? b.floors.min : `${b.floors.min} à ${b.floors.max}`} étage(s), toits {ROOF[b.roof]}</dd>
        <dt>Enduits</dt><dd>{b.palette.map((c) => COLOUR[c] ?? c).join(", ")}</dd>
        <dt>Moment</dt><dd>{TIME[b.time_of_day] ?? b.time_of_day}</dd>
      </dl>
      {b.unsupported.length > 0 && (
        <>
          <p className="wf-small"><strong>Non pris en charge</strong></p>
          <ul className="wf-small wf-warn-list" data-testid="wf-unsupported">
            {b.unsupported.map((u) => <li key={u}>{u}</li>)}
          </ul>
        </>
      )}
      {b.assumptions.length > 0 && (
        <details className="wf-small">
          <summary>Hypothèses ({b.assumptions.length})</summary>
          <ul>{b.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
        </details>
      )}
    </div>
  );
}
