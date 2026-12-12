import type { RunCosts, RunState, RunTask } from "../api/client";
import type { WorldEvent } from "../protocol/types";

const TASK_LABEL: Record<string, string> = {
  queued: "en attente", running: "en cours", validating: "validation", succeeded: "terminée",
  failed: "échec", blocked: "bloquée", skipped: "ignorée (dépendance en échec)", cancelled: "annulée",
};

const BLOCKED_LABEL: Record<string, string> = {
  local_only: "Le run demande un modèle externe alors que le budget est « local uniquement » : le fournisseur n'a pas été appelé.",
  provider_timeout: "Le fournisseur n'a pas répondu à temps. La réservation reste ouverte jusqu'au rapprochement avec sa facture.",
  unknown_usage: "Le coût d'un appel est inconnu : il faut le rapprocher avant toute nouvelle tentative.",
  budget_exceeded: "Le plafond de budget est atteint : aucun nouvel appel payant.",
  rate_missing: "Aucun tarif en vigueur pour ce modèle : appel refusé.",
  rate_synthetic: "Tarif de test refusé dans cet environnement.",
  provider_unavailable: "Ce fournisseur n'est pas configuré.",
  bound_unknown: "Impossible de borner le coût de l'appel : refusé.",
};

export function formatDuration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  return s % 60 ? `${m} min ${s % 60} s` : `${m} min`;
}

function blockedMessage(reason: string | null): string {
  if (!reason) return "Le run attend une décision.";
  const code = reason.split(":")[0];
  return BLOCKED_LABEL[code] ?? reason;
}

function liveness(task: RunTask, driftSeconds: number): { label: string; tone: string } | null {
  const live = task.liveness;
  if (!live) return null;
  if (live.state === "lost") return { label: "worker perdu — reprise automatique", tone: "lost" };
  if (live.state === "silent") {
    return {
      label: `silencieux depuis ${formatDuration(live.silent_for_s + driftSeconds)} — worker vivant`,
      tone: "silent",
    };
  }
  return { label: `actif depuis ${formatDuration(live.elapsed_s + driftSeconds)}`, tone: "active" };
}

function money(value: string | null | undefined, currency: string): string {
  return value === null || value === undefined ? "—" : `${value} ${currency}`;
}

interface Props {
  run: RunState | null;
  costs: RunCosts | null;
  summary: WorldEvent | null;
  lastSignalAt: number | null;
  fetchedAt: number;
  now: number;
  onCommand: (name: "resume" | "cancel") => void;
}

export function RunPanel({ run, costs, summary, lastSignalAt, fetchedAt, now, onCommand }: Props) {
  if (!run) {
    return (
      <section>
        <h2>Tâches</h2>
        <p className="wf-muted wf-small">Aucun run.</p>
      </section>
    );
  }
  const drift = Math.max(0, (now - fetchedAt) / 1000);
  const keyTitle = new Map(run.tasks.map((t) => [t.key ?? t.task_id, t.title]));
  const supervised = ["running", "pausing", "cancelling"].includes(run.status);
  const currency = costs?.currency ?? run.budget.currency;
  return (
    <section data-testid="wf-run-panel">
      <h2>Tâches <span className="wf-muted wf-small">
        {run.progress.tasks_done}/{run.progress.tasks_total} · {Math.round(run.progress.ratio * 100)} % pondéré
      </span></h2>

      {run.status === "blocked" && (
        <div className="wf-blocked" role="alert" data-testid="wf-blocked">
          <strong>Run bloqué</strong>
          <p>{blockedMessage(run.blocked_reason)}</p>
          <div className="wf-actions">
            <button className="wf-button-sm" onClick={() => onCommand("resume")}>Réessayer</button>
            <button className="wf-button-sm" onClick={() => onCommand("cancel")}>Annuler le run</button>
          </div>
        </div>
      )}

      {supervised && lastSignalAt !== null && (
        <p className="wf-supervisor wf-small" data-testid="wf-supervisor">
          Superviseur : dernier signal il y a {formatDuration((now - lastSignalAt) / 1000)}
        </p>
      )}
      {summary && (
        <p className="wf-summary" data-testid="wf-summary" aria-live="polite">
          {String((summary.payload as { message?: unknown }).message ?? "")}
        </p>
      )}

      <ol className="wf-tasks">
        {run.tasks.map((t) => {
          const live = liveness(t, drift);
          const fraction = t.progress?.fraction;
          return (
            <li key={t.task_id} className={`wf-task wf-task-${t.status}`} data-testid="wf-task"
              data-state={t.liveness?.state ?? t.status}>
              <div className="wf-task-head">
                <span>{t.title}</span>
                <span className="wf-muted">
                  {TASK_LABEL[t.status] ?? t.status}
                  {t.attempts > 1 ? ` (essai ${t.attempts}/${t.max_attempts})` : ""}
                </span>
              </div>
              {t.depends_on.length > 0 && t.status === "queued" && (
                <div className="wf-muted wf-small">
                  après : {t.depends_on.map((d) => keyTitle.get(d) ?? d).join(", ")}
                </div>
              )}
              {live && <div className={`wf-live wf-live-${live.tone}`}>{live.label}</div>}
              {typeof fraction === "number" && t.status === "running" && (
                <div className="wf-progress" role="progressbar" aria-valuemin={0} aria-valuemax={100}
                  aria-valuenow={Math.round(fraction * 100)} aria-label={t.title}>
                  <span style={{ width: `${Math.round(fraction * 100)}%` }} />
                </div>
              )}
              {t.progress?.message && t.status === "running" && (
                <div className="wf-muted wf-small">{t.progress.message}</div>
              )}
              {t.has_checkpoint && t.status !== "succeeded" && (
                <div className="wf-muted wf-small">Point de reprise enregistré</div>
              )}
              {t.error && !["succeeded", "blocked"].includes(t.status) && (
                <div className="wf-task-error wf-small">{t.error}</div>
              )}
            </li>
          );
        })}
      </ol>

      <div className="wf-costs" data-testid="wf-costs">
        <h3>Budget</h3>
        <dl className="wf-inspector">
          <dt>Mode</dt>
          <dd>{run.budget.mode === "LOCAL_ONLY" ? "Local uniquement (plafond externe 0)" : run.budget.mode}</dd>
          <dt>Coût externe</dt>
          <dd>{money(costs?.computed, currency)} calculé · {money(costs?.reserved, currency)} réservé</dd>
          <dt>Plafond</dt>
          <dd>{money(costs?.maximum ?? run.budget.maximum, currency)}</dd>
          {costs && costs.unknown.count > 0 && (<>
            <dt>Inconnu</dt>
            <dd className="wf-task-error">
              {costs.unknown.count} appel(s), {money(costs.unknown.reserved, currency)} réservé jusqu'au rapprochement
            </dd>
          </>)}
          {costs && (<>
            <dt>Appels</dt>
            <dd>
              {costs.local_calls} local(aux), {costs.external_calls - costs.refused_calls} externe(s),
              {" "}{costs.refused_calls} refusé(s)
            </dd>
          </>)}
        </dl>
        {costs && costs.lines.length > 0 && (
          <details>
            <summary className="wf-small">Détail des appels ({costs.lines.length})</summary>
            <ul className="wf-cost-lines">
              {costs.lines.map((line) => (
                <li key={line.call_id}>
                  <span>{line.provider}/{line.model}{line.local ? " (local)" : ""}</span>
                  <span className="wf-muted">
                    {line.status} · {line.local ? "0 API" : money(line.computed ?? line.reserved, line.currency)}
                    {line.status === "refused" && line.reason ? ` — ${line.reason.split(":")[0]}` : ""}
                  </span>
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </section>
  );
}
