// M5 studio panel: Blender enrichment, remote workers and visual QA.
// - "Enrichir (Blender)" starts the enrichment run (needs a stable playable
//   head); Blender and browser steps wait for a remote agent with that
//   capability — the run is blocked "no_worker" otherwise, and says so.
// - Workers: live agents (capability, last contact) and the tenant's tokens.
//   A new token is shown ONCE, to be pasted into the agent on the PC.
// - QA: every iteration with its issues, the local fixes, the four real
//   captures (before/after per view), the kept version and the perf profile.

import { useEffect, useState } from "react";
import {
  WFApiError, wfApi, type QaIteration, type RunQa, type RunState, type WorkerInfo, type WorkerToken,
} from "../api/client";

const SEVERITY_LABEL: Record<string, string> = {
  critical: "critique", major: "majeur", minor: "mineur", info: "info",
};

const RULE_LABEL: Record<string, string> = {
  support_height: "hauteur d'appui", crown_clearance: "houppier / façade",
  door_clearance: "porte dégagée", overlap: "chevauchement", exposure: "exposition",
  dark_view: "vue sombre", missing_material: "matériau manquant", render_error: "erreur de rendu",
  triangle_budget: "budget triangles",
};

function useBlobUrl(sha: string | null): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!sha) return;
    let revoked = false;
    let objectUrl: string | null = null;
    wfApi.blob(sha).then((buffer) => {
      if (revoked) return;
      objectUrl = URL.createObjectURL(new Blob([buffer], { type: "image/jpeg" }));
      setUrl(objectUrl);
    }).catch(() => setUrl(null));
    return () => {
      revoked = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [sha]);
  return url;
}

function Capture({ sha, alt }: { sha: string | null; alt: string }) {
  const url = useBlobUrl(sha);
  if (!sha) return <div className="wf-qa-shot wf-muted wf-small">—</div>;
  return url ? <img className="wf-qa-shot" src={url} alt={alt} loading="lazy" />
    : <div className="wf-qa-shot wf-muted wf-small">…</div>;
}

export function BeforeAfter({ iterations }: { iterations: QaIteration[] }) {
  const [view, setView] = useState<string | null>(null);
  if (iterations.length === 0) return null;
  const first = iterations[0];
  const last = iterations[iterations.length - 1];
  const names = first.views.map((v) => v.name);
  const current = view ?? names[0];
  const shot = (it: QaIteration) => it.views.find((v) => v.name === current)?.sha256 ?? null;
  return (
    <div data-testid="wf-qa-before-after">
      <div className="wf-qa-tabs" role="tablist">
        {first.views.map((v) => (
          <button key={v.name} role="tab" aria-selected={v.name === current}
            className="wf-button-sm" onClick={() => setView(v.name)}>{v.label}</button>
        ))}
      </div>
      <div className="wf-qa-pair">
        <figure><Capture sha={shot(first)} alt={`QA ${first.iteration} — ${current}`} />
          <figcaption>Avant (QA {first.iteration}, score {first.score})</figcaption></figure>
        <figure><Capture sha={shot(last)} alt={`QA ${last.iteration} — ${current}`} />
          <figcaption>Après (QA {last.iteration}, score {last.score})</figcaption></figure>
      </div>
    </div>
  );
}

function QaSection({ qa }: { qa: RunQa }) {
  const final = qa.iterations.find((i) => i.final);
  return (
    <section className="wf-qa" data-testid="wf-qa">
      <h2>QA visuelle</h2>
      {qa.iterations.length === 0 && <p className="wf-muted wf-small">En attente des premières captures réelles.</p>}
      <ol className="wf-qa-iterations">
        {qa.iterations.map((it) => (
          <li key={it.iteration}>
            <strong>QA {it.iteration}</strong> · score {it.score} · {it.issues.length} constat(s)
            {it.fixes.length > 0 && <> · {it.fixes.length} correction(s) locale(s)</>}
            {it.skipped && <span className="wf-muted"> · ignorée ({it.skipped})</span>}
            {Object.keys(it.by_rule).length > 0 && (
              <div className="wf-small wf-muted">
                {Object.entries(it.by_rule).map(([rule, n]) => `${RULE_LABEL[rule] ?? rule} ×${n}`).join(" · ")}
              </div>
            )}
          </li>
        ))}
      </ol>
      {final && (
        <p className="wf-small" data-testid="wf-qa-kept">
          Version conservée : {final.kept === "current" ? `QA ${final.iteration}` : final.kept}
          {final.best ? ` (score ${final.best.score})` : ""}.
        </p>
      )}
      <BeforeAfter iterations={qa.iterations} />
      {final && final.issues.length > 0 && (
        <details>
          <summary className="wf-small">Constats restants ({final.issues.length})</summary>
          <ul className="wf-small">
            {final.issues.slice(0, 30).map((issue, i) => (
              <li key={i}>[{SEVERITY_LABEL[issue.severity]}] {issue.message}
                {issue.views && issue.views.length > 0 && <span className="wf-muted"> — vues : {issue.views.join(", ")}</span>}
              </li>
            ))}
          </ul>
        </details>
      )}
      {qa.perf && (
        <div data-testid="wf-qa-perf" className="wf-small">
          <h3>Performance</h3>
          <p><strong>{qa.perf.verdict}</strong> — min. {qa.perf.summary.avg_fps_min} i/s moyen,
            1 % bas {qa.perf.summary.low1_fps_min} i/s, p95 {qa.perf.summary.p95_ms_max} ms
            {qa.perf.summary.loaded_mb !== null && <>, {qa.perf.summary.loaded_mb} Mo chargés</>}
            {" "}(cible {qa.perf.target.fps} i/s, 1 % bas ≥ {qa.perf.target.low_1pct_fps}).</p>
          <p className="wf-muted">Matériel : {String(qa.perf.profile.gpu ?? "GPU inconnu")} ·
            {" "}{String(qa.perf.profile.browser ?? "")} · {(qa.perf.profile.viewport as number[] | undefined)?.join("×")}</p>
        </div>
      )}
    </section>
  );
}

function WorkersSection({ canAdmin }: { canAdmin: boolean }) {
  const [workers, setWorkers] = useState<WorkerInfo[]>([]);
  const [tokens, setTokens] = useState<WorkerToken[]>([]);
  const [created, setCreated] = useState<WorkerToken | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    try {
      setWorkers((await wfApi.workers()).items);
      if (canAdmin) setTokens((await wfApi.workerTokens()).items);
    } catch (e) {
      setError(e instanceof WFApiError ? e.message : String(e));
    }
  }

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 15000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [canAdmin]);

  const live = workers.filter((w) => w.status === "active");
  const has = (cap: string) => live.some((w) => w.capabilities.includes(cap));
  return (
    <section data-testid="wf-workers">
      <h2>Workers</h2>
      <p className="wf-small">
        Blender : <strong>{has("blender") ? "disponible" : "absent"}</strong> · Navigateur (QA) :{" "}
        <strong>{has("browser") ? "disponible" : "absent"}</strong>
      </p>
      <ul className="wf-small">
        {live.filter((w) => w.kind === "remote").map((w) => (
          <li key={w.worker_id}>{w.label ?? "agent"} — {w.capabilities.join(", ")} · vu il y a {Math.round(w.last_seen_s)} s</li>
        ))}
      </ul>
      {canAdmin && (
        <>
          <button className="wf-button-sm" onClick={async () => {
            try {
              setCreated(await wfApi.createWorkerToken("PC", ["blender", "browser"]));
              await refresh();
            } catch (e) {
              setError(e instanceof WFApiError ? e.message : String(e));
            }
          }}>Nouveau jeton d'agent</button>
          {created?.token && (
            <div className="wf-notice" role="status" data-testid="wf-token-once">
              <p className="wf-small">{created.notice}</p>
              <code className="wf-mono wf-small" style={{ wordBreak: "break-all" }}>{created.token}</code>
              <p className="wf-small wf-muted">Sur le PC : variable d'environnement WF_AGENT_TOKEN, puis
                {" "}<code>python -m app.domain.worldfactory.agent</code>.</p>
              <button className="wf-link" onClick={() => setCreated(null)}>J'ai copié le jeton</button>
            </div>
          )}
          <ul className="wf-small">
            {tokens.map((t) => (
              <li key={t.token_id}>
                {t.label} · {t.capabilities.join(", ")} · {t.status}
                {t.status === "active" && (
                  <button className="wf-link" onClick={async () => {
                    await wfApi.revokeWorkerToken(t.token_id);
                    await refresh();
                  }}>Révoquer</button>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
      {error && <p className="wf-small wf-error">{error}</p>}
    </section>
  );
}

export function EnrichPanel({ worldId, branchId, run, stableId, busy, onRun, onNotice }: {
  worldId: string;
  branchId: string;
  run: RunState | null;
  stableId: string | null;
  busy: boolean;
  onRun: (runId: string) => void;
  onNotice: (message: string) => void;
}) {
  const [qa, setQa] = useState<RunQa | null>(null);
  const [me, setMe] = useState<{ role: string; can_write: boolean } | null>(null);
  useEffect(() => {
    wfApi.me().then(setMe).catch(() => setMe(null));
  }, []);
  const canWrite = Boolean(me?.can_write);
  const canAdmin = me?.role === "owner";
  const enrichRun = run?.kind === "enrich" ? run : null;
  const runKey = enrichRun ? `${enrichRun.run_id}:${enrichRun.progress.tasks_done}:${enrichRun.status}` : null;

  useEffect(() => {
    if (!enrichRun) {
      setQa(null);
      return;
    }
    let cancelled = false;
    wfApi.runQa(enrichRun.run_id).then((data) => { if (!cancelled) setQa(data); }).catch(() => undefined);
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runKey]);

  async function enrich() {
    try {
      const accepted = await wfApi.enrich(worldId, branchId, crypto.randomUUID());
      onRun(accepted.run_id);
      onNotice(`Enrichissement lancé : ${accepted.blender_steps} étapes Blender `
        + `(${accepted.reused_steps} réutilisées du catalogue), puis QA visuelle et mesure de performance.`);
    } catch (e) {
      onNotice(e instanceof WFApiError ? e.message : String(e));
    }
  }

  return (
    <>
      <section data-testid="wf-enrich">
        <h2>Détail (Blender)</h2>
        <p className="wf-small wf-muted">
          Matériaux PBR, ciel physique, bâtiments paramétriques, arbres et mobilier générés par des
          scripts Blender approuvés sur votre PC, puis vérifiés par captures réelles.
        </p>
        <button className="wf-button-sm" data-testid="wf-enrich-button"
          disabled={busy || !stableId || !canWrite}
          title={!stableId ? "Rendez d'abord le monde jouable" : busy ? "Un run modifie ce monde" : ""}
          onClick={() => void enrich()}>
          Enrichir (Blender)
        </button>
        {enrichRun?.status === "blocked" && (
          <p className="wf-small wf-error" role="alert">
            Bloqué : {(enrichRun.blocked_reason ?? "").replace(/^no_worker: /, "")}
          </p>
        )}
      </section>
      {qa && <QaSection qa={qa} />}
      <WorkersSection canAdmin={canAdmin} />
    </>
  );
}
