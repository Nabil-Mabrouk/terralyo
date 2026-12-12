import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { Link, useParams } from "react-router-dom";
import SEO from "../../../components/seo/SEO";
import { useAuth } from "../../../context/AuthContext";
import { WFApiError, wfApi, type RevisionSummary, type RunState, type WorldSummary } from "../api/client";
import type { SceneEntity, WorldEvent } from "../protocol/types";
import { LiveWorld } from "../runtime/liveWorld";
import { SceneRuntime } from "../runtime/sceneRuntime";
import "./studio.css";

const ACTIVE = new Set(["queued", "planning", "running", "pausing", "cancelling", "paused"]);

const RUN_LABEL: Record<string, string> = {
  queued: "En file", planning: "Planification", running: "En cours", pausing: "Pause demandée",
  paused: "En pause", cancelling: "Annulation…", cancelled: "Annulé", succeeded: "Terminé",
  partial: "Partiel", blocked: "Bloqué", failed: "Échec",
};

function describeEvent(event: WorldEvent): string {
  const p = event.payload as Record<string, unknown>;
  switch (event.type) {
    case "run.started": return "Run démarré";
    case "run.plan_ready": return "Plan prêt";
    case "task.started": return `Tâche démarrée : ${String(p.title ?? "")}`;
    case "task.completed": return `Tâche terminée : ${String(p.title ?? "")}`;
    case "task.failed": return `Échec : ${String(p.title ?? "")} — ${String(p.error ?? "")}`;
    case "revision.committed": return `Révision : ${String(p.reason ?? "")}`;
    case "revision.stable": return "Révision stable promue";
    case "run.heartbeat": return "Battement du superviseur";
    case "run.completed": return `Run ${RUN_LABEL[String(p.status)] ?? String(p.status)}`;
    case "run.paused": return "Run en pause";
    case "run.cancelled": return "Run annulé";
    case "run.summary": return String(p.message ?? "Résumé");
    default: return event.type;
  }
}

function entityLabel(entity: SceneEntity): string {
  const label = (entity.components as { label?: string }).label;
  return label ? `${label}` : entity.entity_id;
}

export default function StudioPage() {
  const { worldId = "" } = useParams();
  const { user, loading } = useAuth();
  const [world, setWorld] = useState<WorldSummary | null>(null);
  const [fatal, setFatal] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    wfApi.getWorld(worldId).then(setWorld).catch((e: unknown) => {
      setFatal(e instanceof WFApiError ? e.message : String(e));
    });
  }, [user, worldId]);

  if (loading) return <div className="wf-studio wf-center">Chargement…</div>;
  if (!user) {
    return (
      <div className="wf-studio wf-center">
        <p>Connexion requise.</p>
        <Link className="wf-button" to="/login">Se connecter</Link>
      </div>
    );
  }
  if (fatal) {
    return (
      <div className="wf-studio wf-center">
        <p role="alert">{fatal}</p>
        <Link className="wf-button" to="/studio">Retour aux mondes</Link>
      </div>
    );
  }
  if (!world?.branch) return <div className="wf-studio wf-center">Chargement du monde…</div>;
  return <Studio world={world} branchId={world.branch.branch_id} />;
}

function Studio({ world, branchId }: { world: WorldSummary; branchId: string }) {
  const live = useMemo(() => new LiveWorld(world.world_id, branchId), [world.world_id, branchId]);
  const state = useSyncExternalStore(live.subscribe, live.getState);
  const hostRef = useRef<HTMLDivElement>(null);
  const runtimeRef = useRef<SceneRuntime | null>(null);
  const [rendered, setRendered] = useState<string | null>(null);
  const [assetError, setAssetError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [revisions, setRevisions] = useState<RevisionSummary[]>([]);
  const [runId, setRunId] = useState<string | null>(
    world.branch?.active_run_id ?? world.branch?.last_run_id ?? null,
  );
  const [run, setRun] = useState<RunState | null>(null);
  const [stats, setStats] = useState<ReturnType<SceneRuntime["stats"]> | null>(null);
  const reducedMotion = useMemo(
    () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false, [],
  );

  // Live controller lifecycle.
  useEffect(() => {
    void live.start();
    return () => live.stop();
  }, [live]);

  // Three.js runtime lifecycle.
  useEffect(() => {
    if (!hostRef.current) return;
    const runtime = new SceneRuntime(hostRef.current, wfApi.blob, {
      onRendered: (rev) => {
        setRendered(rev);
        setAssetError(null);
      },
      onError: setAssetError,
      onSelect: setSelected,
    }, reducedMotion);
    runtimeRef.current = runtime;
    const timer = window.setInterval(() => setStats(runtime.stats()), 1000);
    return () => {
      window.clearInterval(timer);
      runtime.dispose();
      runtimeRef.current = null;
    };
  }, [reducedMotion]);

  // Displayed snapshot -> viewport.
  useEffect(() => {
    const runtime = runtimeRef.current;
    if (!runtime || !state.displayed) return;
    const highlight = state.lastHighlight?.revisionId === state.displayed.revision_id
      ? state.lastHighlight.entityIds : [];
    void runtime.reconcile(state.displayed, highlight);
  }, [state.displayed, state.lastHighlight]);

  useEffect(() => runtimeRef.current?.select(selected), [selected, rendered]);

  // Timeline (refetched when revisions change).
  useEffect(() => {
    wfApi.revisions(world.world_id, branchId).then((r) => setRevisions(r.items)).catch(() => undefined);
  }, [world.world_id, branchId, state.revisionsVersion]);

  // Run state follows run/task events of the stream.
  const latestRunEvent = state.events.find((e) => e.run_id && (e.type.startsWith("run.") || e.type.startsWith("task.")));
  useEffect(() => {
    if (latestRunEvent?.run_id) setRunId(latestRunEvent.run_id);
  }, [latestRunEvent?.run_id]);
  const refreshRun = useCallback(() => {
    if (runId) wfApi.run(runId).then(setRun).catch(() => undefined);
  }, [runId]);
  useEffect(refreshRun, [refreshRun, latestRunEvent?.event_id]);

  async function command(name: "pause" | "resume" | "cancel") {
    if (!runId) return;
    setRun(await wfApi.command(runId, name));
  }

  const displayed = state.displayed;
  const entities = displayed?.entities ?? [];
  const selectedEntity = entities.find((e) => e.entity_id === selected) ?? null;
  const roots = entities.filter((e) => e.parent_id === null);
  const childrenOf = (id: string) => entities.filter((e) => e.parent_id === id);
  const provenance = (displayed?.provenance ?? {}) as Record<string, unknown>;
  const loadingAssets = displayed !== null && rendered !== displayed.revision_id;
  const timeline = [...revisions].sort((a, b) => a.ordinal - b.ordinal);

  return (
    <div className="wf-studio">
      <SEO title={world.name} noindex />
      <header className="wf-topbar">
        <Link to="/studio" className="wf-brand">terralyo</Link>
        <span className="wf-world-name" title={world.prompt ?? ""}>{world.name}</span>
        {run && (
          <span className={`wf-badge wf-badge-${run.status}`} data-testid="wf-run-status">
            {RUN_LABEL[run.status] ?? run.status} · {Math.round(run.progress.ratio * 100)} %
          </span>
        )}
        {run && ACTIVE.has(run.status) && (
          <span className="wf-actions">
            {run.status === "paused" || run.status === "pausing"
              ? <button className="wf-button-sm" onClick={() => void command("resume")}>Reprendre</button>
              : <button className="wf-button-sm" onClick={() => void command("pause")}>Pause</button>}
            <button className="wf-button-sm" onClick={() => void command("cancel")}>Annuler</button>
          </span>
        )}
        <span className="wf-cost" title="Aucun modèle externe n'est configuré">Coût IA : 0 USD</span>
        <span className={`wf-stream wf-stream-${state.stream}`} aria-live="polite">
          {state.stream === "open" ? "● en direct" : state.stream === "retrying" ? "◌ reconnexion…" : state.stream}
        </span>
        <button className="wf-button-sm" disabled title="Disponible au jalon M4 (physique et contrôleur validés)">
          Jouer
        </button>
      </header>

      <aside className="wf-left" aria-label="Arbre du monde">
        <h2>Monde</h2>
        <p className="wf-muted wf-small">
          {String(provenance.mode ?? "") === "synthetic_fixture"
            ? "Fixture procédurale fictive — ni photoréaliste, ni géographique."
            : ""}
        </p>
        <ul className="wf-tree">
          {roots.map((e) => (
            <li key={e.entity_id}>
              <button className={e.entity_id === selected ? "wf-sel" : ""} onClick={() => setSelected(e.entity_id)}
                onDoubleClick={() => runtimeRef.current?.focus(e.entity_id)}>
                {entityLabel(e)}
              </button>
              {childrenOf(e.entity_id).length > 0 && (
                <ul>
                  {childrenOf(e.entity_id).map((c) => (
                    <li key={c.entity_id}>
                      <button className={c.entity_id === selected ? "wf-sel" : ""} onClick={() => setSelected(c.entity_id)}>
                        {entityLabel(c)}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ul>
      </aside>

      <main className="wf-viewport">
        <div ref={hostRef} className="wf-canvas-host" data-testid="wf-viewport"
          data-rendered-revision={rendered ?? ""} data-entity-count={entities.length}
          data-live-revision={state.live?.revision_id ?? ""} data-resync-count={state.resyncCount}
          data-stream={state.stream} />
        <div className="wf-overlay">
          {state.mode === "history" && (
            <div className="wf-history-banner" role="status">
              Historique — révision {timeline.find((r) => r.revision_id === state.historyRevisionId)?.ordinal ?? "?"}
              {state.newRevisionsWhileAway > 0 && ` · ${state.newRevisionsWhileAway} nouvelle(s) révision(s)`}
              <button className="wf-button-sm" onClick={() => live.backToLive()}>Retour au direct</button>
            </div>
          )}
          {state.lastHighlight && state.mode === "live" && (
            <div className="wf-highlight" aria-live="polite">{state.lastHighlight.reason}</div>
          )}
          {loadingAssets && <div className="wf-loading">Chargement des assets…</div>}
          {assetError && <div className="wf-error-toast" role="alert">{assetError}</div>}
          {state.error && <div className="wf-error-toast" role="alert">{state.error}</div>}
          {entities.length === 0 && <div className="wf-empty">Monde vide — en attente des premières données réelles.</div>}
        </div>
      </main>

      <aside className="wf-right" aria-label="Activité">
        <section>
          <h2>Tâches</h2>
          <ol className="wf-tasks">
            {run?.tasks.map((t) => (
              <li key={t.task_id} className={`wf-task wf-task-${t.status}`}>
                <span>{t.title}</span>
                <span className="wf-muted">{t.status}{t.attempts > 1 ? ` (essai ${t.attempts})` : ""}</span>
              </li>
            ))}
          </ol>
        </section>
        <section>
          <h2>Inspecteur</h2>
          {selectedEntity ? (
            <dl className="wf-inspector">
              <dt>ID</dt><dd>{selectedEntity.entity_id}</dd>
              <dt>Asset</dt><dd>{selectedEntity.asset_ref}</dd>
              <dt>Hash</dt><dd className="wf-mono">{displayed?.assets[selectedEntity.asset_ref]?.sha256.slice(0, 16)}…</dd>
              <dt>Position (m)</dt><dd>{selectedEntity.transform.position_m.join(", ")}</dd>
              <dt>Échelle</dt><dd>{selectedEntity.transform.scale.join(", ")}</dd>
              <dt>Parent</dt><dd>{selectedEntity.parent_id ?? "—"}</dd>
              <dt>Source</dt><dd>Générateur procédural (fictif)</dd>
            </dl>
          ) : <p className="wf-muted wf-small">Cliquez un objet dans la scène ou l'arbre.</p>}
        </section>
        <section className="wf-events-section">
          <h2>Événements</h2>
          <ol className="wf-events">
            {state.events.slice(0, 60).map((e) => (
              <li key={e.event_id}>
                <span className="wf-mono wf-muted">#{e.sequence}</span> {describeEvent(e)}
              </li>
            ))}
          </ol>
        </section>
        {stats && (
          <p className="wf-muted wf-small wf-mono">
            {stats.entities} entités · {stats.assets} assets · {stats.drawCalls} draw calls · {stats.triangles} triangles
          </p>
        )}
      </aside>

      <footer className="wf-timeline" aria-label="Historique des révisions">
        <ol>
          {timeline.map((r) => {
            const current = state.mode === "history" ? state.historyRevisionId === r.revision_id : r.is_work_head;
            return (
              <li key={r.revision_id}>
                <button
                  className={`wf-rev ${current ? "wf-rev-current" : ""}`}
                  onClick={() => void live.showRevision(r.revision_id)}
                  title={r.reason}
                  data-testid={`wf-rev-${r.ordinal}`}
                >
                  <strong>v{r.ordinal}</strong>
                  <span>{r.ordinal === 0 ? "Monde vide" : r.reason}</span>
                  <span className="wf-muted">{r.status === "validated" ? "stable" : "prévisualisation"} · {r.entity_count} entités</span>
                </button>
              </li>
            );
          })}
        </ol>
        {state.mode === "history" && (
          <button className="wf-button-sm" onClick={() => live.backToLive()}>Retour au direct</button>
        )}
      </footer>
    </div>
  );
}
