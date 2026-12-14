import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import SEO from "../../../components/seo/SEO";
import { useAuth } from "../../../context/AuthContext";
import {
  WFApiError, wfApi, type RevisionSummary, type RunCosts, type RunState, type WorldSummary,
} from "../api/client";
import type { RevisionCommittedPayload, SceneEntity, WorldEvent } from "../protocol/types";
import { LiveWorld } from "../runtime/liveWorld";
import { SceneRuntime } from "../runtime/sceneRuntime";
import PlayView from "./PlayView";
import { EnrichPanel } from "./EnrichPanel";
import { BriefPanel } from "./Agent";
import { ProvenanceList, RealPlacePanel, type ProvenanceRecord } from "./RealPlace";
import { RunPanel } from "./RunPanel";
import "./studio.css";

const ACTIVE = new Set(["queued", "planning", "running", "pausing", "cancelling", "paused", "blocked"]);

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
    case "revision.stable": return "Révision stable promue (jouable)";
    case "run.heartbeat": return "Battement du superviseur";
    case "run.completed": return `Run ${RUN_LABEL[String(p.status)] ?? String(p.status)}`;
    case "run.paused": return "Run en pause";
    case "run.cancelled": return "Run annulé";
    case "run.summary": return String(p.message ?? "Résumé");
    case "run.blocked": return `Run bloqué : ${String(p.message ?? "")}`;
    case "task.blocked": return `Tâche bloquée : ${String(p.title ?? "")}`;
    case "task.cancelled": return `Tâche annulée : ${String(p.title ?? "")}`;
    case "task.progress": return `${String(p.title ?? "")} : ${String(p.message ?? "")}`;
    case "checkpoint.saved": return `Point de reprise : ${String(p.title ?? "")}`;
    case "budget.blocked": return `Budget : ${String(p.message ?? p.reason ?? "appel refusé")}`;
    case "budget.warning": return `Alerte budget : ${String(p.ratio ?? "")} du plafond`;
    case "budget.updated": return "Budget mis à jour";
    default: return event.type;
  }
}

const REBUILD_LABEL: Record<string, string> = {
  local_material: "matériau local", preview: "aperçu", mesh: "maillage", collision: "collision",
  shadows: "ombres", footprint: "emprise au sol", nav: "navigation", audio_source: "source sonore",
  audio_mix: "mix audio",
};
const DOMAIN_LABEL: Record<string, string> = {
  mesh: "maillage", collision: "collision", nav: "navigation", materials: "matériaux", audio: "son",
};
const label = (map: Record<string, string>, items: string[] = []) =>
  items.map((i) => map[i] ?? i).join(", ") || "—";

function suggestionsFor(entity: SceneEntity): string[] {
  const components = entity.components as { dimensions_m?: unknown; roof?: unknown; audio?: unknown };
  const list = components.dimensions_m
    ? ["Enduit bleu", "Ajoute un étage", "Rends la façade plus ancienne", "Ajoute un son de fontaine"]
    : components.roof ? ["Toiture grise", "Toiture terre cuite"]
      : ["Teinte verte", "Ajoute un son de vagues"];
  return components.audio ? [...list, "Plus fort", "Coupe le son"] : list;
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
  if (!world?.branch || world.world_id !== worldId) {
    return <div className="wf-studio wf-center">Chargement du monde…</div>;
  }
  return <Studio key={world.world_id} world={world} branchId={world.branch.branch_id} />;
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
  const [sound, setSound] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [playing, setPlaying] = useState<string | null>(null); // stable revision opened in play mode
  const navigate = useNavigate();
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

  // Run state follows run/task/budget events of the stream.
  const RUN_EVENT = /^(run|task|budget|checkpoint)\./;
  const latestRunEvent = state.events.find((e) => e.run_id && RUN_EVENT.test(e.type));
  useEffect(() => {
    if (latestRunEvent?.run_id) setRunId(latestRunEvent.run_id);
  }, [latestRunEvent?.run_id]);
  const [costs, setCosts] = useState<RunCosts | null>(null);
  const [fetchedAt, setFetchedAt] = useState(() => Date.now());
  const refreshRun = useCallback(() => {
    if (!runId) return;
    wfApi.run(runId).then((value) => { setRun(value); setFetchedAt(Date.now()); }).catch(() => undefined);
    wfApi.costs(runId).then(setCosts).catch(() => undefined);
  }, [runId]);
  useEffect(refreshRun, [refreshRun, latestRunEvent?.event_id]);

  async function command(name: "pause" | "resume" | "cancel") {
    if (!runId) return;
    try {
      setRun(await wfApi.command(runId, name));
      setFetchedAt(Date.now());
    } catch (e) {
      setNotice(e instanceof WFApiError ? e.message : String(e));
    }
  }

  const busy = run !== null && ACTIVE.has(run.status);
  // Supervisor freshness: last durable event of this run (heartbeat, progress, summary...).
  const runSummary = state.events.find((e) => e.run_id === runId && e.type === "run.summary") ?? null;
  const lastRunEvent = state.events.find((e) => e.run_id === runId) ?? null;
  const lastSignalAt = lastRunEvent ? Date.parse(lastRunEvent.occurred_at) : null;
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!busy) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [busy]);

  async function restore(targetRevision: string, why: string) {
    const head = state.live?.revision_id;
    if (!head) return;
    try {
      const result = await wfApi.rollback(world.world_id, branchId, head, targetRevision, crypto.randomUUID());
      live.backToLive();
      setNotice(`${why} : nouvelle révision v${result.ordinal}, contenu identique à la cible.`);
    } catch (e) {
      setNotice(e instanceof WFApiError ? e.message : String(e));
    }
  }

  async function forkFrom(revisionId: string, ordinal: number | undefined) {
    try {
      const fork = await wfApi.fork(world.world_id, branchId, revisionId,
        `${world.name.slice(0, 150)} — copie v${ordinal ?? "?"}`, crypto.randomUUID());
      navigate(`/studio/${fork.world_id}`);
    } catch (e) {
      setNotice(e instanceof WFApiError ? e.message : String(e));
    }
  }

  async function makePlayable() {
    try {
      const accepted = await wfApi.makePlayable(world.world_id, branchId, crypto.randomUUID());
      setRunId(accepted.run_id);
      setNotice("Mise en jeu lancée : colliders, porte, objet, fontaine, puis validation.");
    } catch (e) {
      setNotice(e instanceof WFApiError ? e.message : String(e));
    }
  }

  // The studio viewport stops rendering while the play view is open.
  useEffect(() => {
    runtimeRef.current?.setSuspended(playing !== null);
    if (playing && sound) {
      runtimeRef.current?.setAudioEnabled(false);
      setSound(false);
    }
  }, [playing, sound]);

  const stableId = state.live?.stable_revision_id ?? null;
  const revisionLabel = (id: string) => {
    const r = revisions.find((x) => x.revision_id === id);
    return r ? `v${r.ordinal}` : id.slice(0, 8);
  };

  function toggleSound() {
    runtimeRef.current?.setAudioEnabled(!sound);
    setSound(!sound);
  }

  // Latest local edit or rollback of the live branch, with its impact report.
  const lastEdit = state.events.find((e) => {
    if (e.type !== "revision.committed") return false;
    const impact = (e.payload as unknown as RevisionCommittedPayload).impact;
    return Boolean(impact?.fields || impact?.rollback_to);
  });
  const lastEditPayload = lastEdit ? (lastEdit.payload as unknown as RevisionCommittedPayload) : null;

  const displayed = state.displayed;
  const entities = displayed?.entities ?? [];
  const selectedEntity = entities.find((e) => e.entity_id === selected) ?? null;
  const roots = entities.filter((e) => e.parent_id === null);
  const childrenOf = (id: string) => entities.filter((e) => e.parent_id === id);
  const provenance = (displayed?.provenance ?? {}) as Record<string, unknown>;
  const loadingAssets = displayed !== null && rendered !== displayed.revision_id;
  const timeline = [...revisions].sort((a, b) => a.ordinal - b.ordinal);
  const timelineRef = useRef<HTMLOListElement>(null);
  useEffect(() => {
    timelineRef.current?.querySelector(".wf-rev-current")
      ?.scrollIntoView({ block: "nearest", inline: "nearest", behavior: reducedMotion ? "auto" : "smooth" });
  }, [revisions, state.mode, state.historyRevisionId, reducedMotion]);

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
            {run.status === "paused" || run.status === "pausing" || run.status === "blocked"
              ? <button className="wf-button-sm" onClick={() => void command("resume")}>Reprendre</button>
              : <button className="wf-button-sm" onClick={() => void command("pause")}>Pause</button>}
            <button className="wf-button-sm" onClick={() => void command("cancel")}>Annuler</button>
          </span>
        )}
        <span className="wf-cost" data-testid="wf-cost"
          title={run?.budget.mode === "LOCAL_ONLY" || !run
            ? "Mode local uniquement : aucun modèle externe ne peut être appelé"
            : `Plafond ${run.budget.maximum} ${run.budget.currency}`}>
          Coût IA externe : {costs?.computed ?? "0"} {costs?.currency ?? "USD"}
          {costs && costs.unknown.count > 0 ? " + inconnu" : ""}
        </span>
        <button className="wf-button-sm" aria-pressed={sound} onClick={toggleSound}
          title="Les sources sonores sont marquées par une sphère verte dans la scène">
          {sound ? "Son activé" : "Activer le son"}
        </button>
        <span className={`wf-stream wf-stream-${state.stream}`} aria-live="polite">
          {state.stream === "open" ? "● en direct" : state.stream === "retrying" ? "◌ reconnexion…" : state.stream}
        </span>
        {stableId ? (
          <button className="wf-button-sm wf-play-button" data-testid="wf-play-button"
            title={stableId === state.live?.revision_id
              ? "Jouer la version stable (identique à la tête de travail)"
              : `Jouer la version stable ${revisionLabel(stableId)} ; les prévisualisations plus récentes ne sont pas jouées`}
            onClick={() => setPlaying(stableId)}>
            Jouer {revisionLabel(stableId)}
          </button>
        ) : (
          <>
            <button className="wf-button-sm" disabled data-testid="wf-play-button"
              title="Aucune version stable jouable : rendez le monde jouable, la validation la promeut">
              Jouer
            </button>
            <button className="wf-button-sm" disabled={busy} data-testid="wf-make-playable"
              title={busy ? "Un run modifie ce monde" : "Ajoute colliders, porte, objet, fontaine et spawn puis valide"}
              onClick={() => void makePlayable()}>
              Rendre jouable
            </button>
          </>
        )}
      </header>

      <aside className="wf-left" aria-label="Arbre du monde">
        <h2>Monde</h2>
        <p className="wf-muted wf-small">
          {String(provenance.mode ?? "") === "synthetic_fixture"
            ? "Fixture procédurale fictive — ni photoréaliste, ni géographique."
            : ""}
        </p>
        {String(provenance.mode ?? "") === "real_address" && <RealPlacePanel provenance={provenance} />}
        {String(provenance.mode ?? "") === "interpreted_prompt" && (
          <BriefPanel worldId={world.world_id} initial={world.brief} refreshKey={run?.progress?.tasks_done} />
        )}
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
          data-stream={state.stream} data-audio-sources={stats?.audioSources ?? 0} />
        <div className="wf-overlay">
          {state.mode === "history" && (
            <div className="wf-history-banner" role="status">
              Historique — révision {timeline.find((r) => r.revision_id === state.historyRevisionId)?.ordinal ?? "?"}
              {state.newRevisionsWhileAway > 0 && ` · ${state.newRevisionsWhileAway} nouvelle(s) révision(s)`}
              <button className="wf-button-sm" onClick={() => live.backToLive()}>Retour au direct</button>
              <button className="wf-button-sm" disabled={busy || !state.historyRevisionId}
                title={busy ? "Un run modifie ce monde" : "Crée une nouvelle révision avec ce contenu ; l'historique est conservé"}
                onClick={() => state.historyRevisionId && void restore(state.historyRevisionId, "Version restaurée")}>
                Restaurer cette version
              </button>
              <button className="wf-button-sm" disabled={!state.historyRevisionId}
                onClick={() => state.historyRevisionId && void forkFrom(state.historyRevisionId,
                  timeline.find((r) => r.revision_id === state.historyRevisionId)?.ordinal)}>
                Dupliquer en nouveau monde
              </button>
            </div>
          )}
          {state.lastHighlight && state.mode === "live" && (
            <div className="wf-highlight" aria-live="polite">{state.lastHighlight.reason}</div>
          )}
          {loadingAssets && <div className="wf-loading">Chargement des assets…</div>}
          {assetError && <div className="wf-error-toast" role="alert">{assetError}</div>}
          {notice && (
            <div className="wf-notice" role="status">
              {notice} <button className="wf-link" onClick={() => setNotice(null)}>Fermer</button>
            </div>
          )}
          {state.error && <div className="wf-error-toast" role="alert">{state.error}</div>}
          {entities.length === 0 && <div className="wf-empty">Monde vide — en attente des premières données réelles.</div>}
        </div>
      </main>

      <aside className="wf-right" aria-label="Activité">
        <RunPanel run={run} costs={costs} summary={runSummary} lastSignalAt={lastSignalAt}
          fetchedAt={fetchedAt} now={now} onCommand={(name) => void command(name)} />
        {world.input_mode !== "address" && (
          <EnrichPanel worldId={world.world_id} branchId={branchId} run={run} stableId={stableId}
            busy={busy} onRun={setRunId} onNotice={setNotice} />
        )}
        {lastEditPayload && state.mode === "live" && (
          <section className="wf-impact" data-testid="wf-impact">
            <h2>{lastEditPayload.impact?.rollback_to ? "Dernier retour arrière" : "Dernière retouche"}</h2>
            <p className="wf-small">{lastEditPayload.reason}</p>
            {lastEditPayload.impact?.fields && (
              <dl className="wf-inspector">
                <dt>Reconstruit</dt><dd>{label(REBUILD_LABEL, lastEditPayload.impact.rebuild)}</dd>
                <dt>Inchangé</dt>
                <dd data-testid="wf-impact-unchanged">
                  {label(DOMAIN_LABEL, lastEditPayload.impact.unchanged)} <span className="wf-muted">(hash identiques)</span>
                </dd>
                {(lastEditPayload.impact.spatial?.children.length ?? 0) > 0 && (
                  <><dt>Suivent</dt><dd>{lastEditPayload.impact.spatial!.children.join(", ")}</dd></>
                )}
                {(lastEditPayload.impact.spatial?.shadow_neighbours.length ?? 0) > 0 && (
                  <><dt>Ombres</dt><dd>{lastEditPayload.impact.spatial!.shadow_neighbours.join(", ")}</dd></>
                )}
                <dt>Voisins</dt>
                <dd>{lastEditPayload.impact.other_entities_unchanged ? "aucune autre entité modifiée" : "autres entités modifiées"}</dd>
              </dl>
            )}
            {lastEditPayload.impact?.fields && lastEditPayload.revision_id === state.live?.revision_id && (
              <button className="wf-button-sm" disabled={busy}
                onClick={() => void restore(lastEditPayload.base_revision, "Retouche annulée")}>
                Annuler cette retouche
              </button>
            )}
          </section>
        )}
        <section>
          <h2>Inspecteur</h2>
          {selectedEntity ? (
            <dl className="wf-inspector" data-testid="wf-inspector">
              <dt>ID</dt><dd>{selectedEntity.entity_id}</dd>
              <dt>Asset</dt><dd>{selectedEntity.asset_ref}</dd>
              <dt>Hash</dt><dd className="wf-mono">{displayed?.assets[selectedEntity.asset_ref]?.sha256.slice(0, 16)}…</dd>
              <dt>Position (m)</dt><dd>{selectedEntity.transform.position_m.join(", ")}</dd>
              <dt>Échelle</dt><dd>{selectedEntity.transform.scale.join(", ")}</dd>
              <dt>Parent</dt><dd>{selectedEntity.parent_id ?? "—"}</dd>
              <EntityDetails entity={selectedEntity} />
              <dt>Source</dt><dd>Générateur procédural (fictif)</dd>
            </dl>
          ) : <p className="wf-muted wf-small">Cliquez un objet dans la scène ou l'arbre.</p>}
          {selectedEntity && state.live && (
            <EditPanel
              key={selectedEntity.entity_id}
              entity={selectedEntity}
              blocked={state.mode === "history" ? "Revenez au direct pour retoucher."
                : busy ? "Un run modifie ce monde : attendez sa fin." : null}
              onSubmit={async (prompt, key) => {
                const accepted = await wfApi.edit(world.world_id, branchId, state.live!.revision_id,
                  selectedEntity.entity_id, prompt, key);
                setRunId(accepted.run_id);
                return accepted.intent.summary;
              }}
            />
          )}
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

      {playing && (
        <PlayView worldId={world.world_id} branchId={branchId} stableRevisionId={playing}
          latestStableId={stableId} revisionLabel={revisionLabel} onExit={() => setPlaying(null)} />
      )}

      <footer className="wf-timeline" aria-label="Historique des révisions">
        <ol ref={timelineRef}>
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
                  <span className="wf-muted">
                    {r.is_stable ? "stable jouable" : r.status === "validated" ? "validée" : "prévisualisation"} · {r.entity_count} entités
                  </span>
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

function EntityDetails({ entity }: { entity: SceneEntity }) {
  const components = entity.components as {
    dimensions_m?: number[]; audio?: { label?: string; gain?: number };
    label?: string; provenance?: ProvenanceRecord[];
    geo?: { source_feature_id?: string; usage?: string; floors?: number | null; clipped?: boolean };
    road?: { width_m?: number; nature?: string; name?: string | null };
    terrain?: { h0_m?: number; relief_m?: number; spacing_m?: number; flat?: boolean; imagery?: string | null; style?: string };
    detail?: {
      simplified?: boolean; roof?: "hip" | "flat"; eave_m?: number; roof_rise_m?: number;
      wall_material?: string | null; roof_material?: string | null; party_walls?: number;
    };
  };
  const material = entity.overrides?.material as { base_color?: number[]; roughness?: number } | undefined;
  const swatch = material?.base_color
    ? `rgb(${material.base_color.slice(0, 3).map((c) => Math.round(Math.pow(c, 1 / 2.2) * 255)).join(",")})`
    : null;
  return (
    <>
      {components.dimensions_m && (<><dt>Dimensions (m)</dt><dd>{components.dimensions_m.join(" × ")}</dd></>)}
      {swatch && (
        <><dt>Teinte</dt><dd><span className="wf-swatch" style={{ background: swatch }} /> surcharge locale</dd></>
      )}
      {components.audio && (
        <><dt>Son</dt><dd>{components.audio.label ?? "ambiance"} · gain {components.audio.gain}</dd></>
      )}
      {components.label && (components.geo || components.road || components.terrain) && (
        <><dt>Objet</dt><dd>{components.label}</dd></>
      )}
      {components.geo?.floors != null && (<><dt>Étages</dt><dd>{components.geo.floors}</dd></>)}
      {components.geo?.clipped && (<><dt>Emprise</dt><dd>découpée au bord de la zone</dd></>)}
      {components.detail?.simplified && (
        <><dt>Forme</dt><dd>volume simplifié : la source ne décrit que l'emprise et la hauteur</dd></>
      )}
      {components.detail && !components.detail.simplified && (
        <>
          <dt>Toit</dt>
          <dd>
            {components.detail.roof === "hip"
              ? `à pans, ${components.detail.roof_rise_m} m au-dessus de la gouttière (${components.detail.eave_m} m)`
              : `plat à ${components.detail.eave_m} m`}
          </dd>
          <dt>Murs</dt><dd>{components.detail.wall_material ?? "matériau inconnu"}</dd>
          <dt>Couverture</dt><dd>{components.detail.roof_material ?? "matériau inconnu"}</dd>
          {!!components.detail.party_walls && (
            <><dt>Mitoyenneté</dt><dd>{components.detail.party_walls} mur(s) aveugle(s)</dd></>
          )}
        </>
      )}
      {components.road?.width_m != null && (<><dt>Largeur (m)</dt><dd>{components.road.width_m}</dd></>)}
      {components.terrain && (
        <><dt>Relief</dt><dd>
          {components.terrain.flat ? "plat (relief indisponible)"
            : `${components.terrain.relief_m} m de dénivelé, pas de ${components.terrain.spacing_m?.toFixed(2)} m`}
        </dd></>
      )}
      {components.terrain && components.terrain.imagery !== undefined && (
        <><dt>Sol</dt><dd>
          {components.terrain.style === "stylized" ? "stylisé (tracé mesuré, palette du jeu)"
            : components.terrain.imagery ? `photo aérienne réelle (${components.terrain.imagery})`
            : "uni (photo aérienne indisponible)"}
        </dd></>
      )}
      {components.provenance && components.provenance.length > 0 && (
        <><dt>Provenance</dt><dd><ProvenanceList records={components.provenance} /></dd></>
      )}
    </>
  );
}

function EditPanel({ entity, blocked, onSubmit }: {
  entity: SceneEntity;
  blocked: string | null;
  onSubmit: (prompt: string, idempotencyKey: string) => Promise<string>;
}) {
  const [prompt, setPrompt] = useState("");
  const [key, setKey] = useState(() => crypto.randomUUID());
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<{ text: string; supported?: string[] } | null>(null);

  function change(value: string) {
    setPrompt(value);
    setKey(crypto.randomUUID()); // one idempotency key per distinct intent
    setError(null);
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!prompt.trim() || pending || blocked) return;
    setPending(true);
    setMessage(null);
    try {
      const summary = await onSubmit(prompt.trim(), key);
      setMessage(`Retouche planifiée : ${summary}`);
      setPrompt("");
      setKey(crypto.randomUUID());
    } catch (e) {
      if (e instanceof WFApiError) {
        const supported = (e.details as { supported?: string[] } | undefined)?.supported;
        setError({ text: e.message, supported });
      } else {
        setError({ text: String(e) });
      }
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="wf-edit" onSubmit={(e) => void submit(e)} aria-label="Retoucher l'objet sélectionné">
      <label htmlFor="wf-edit-prompt">Retoucher {entityLabel(entity)}</label>
      <textarea id="wf-edit-prompt" rows={2} maxLength={400} value={prompt}
        placeholder="Ex. « enduit bleu », « ajoute un étage »" onChange={(e) => change(e.target.value)} />
      <div className="wf-chips">
        {suggestionsFor(entity).map((s) => (
          <button type="button" key={s} className="wf-chip" onClick={() => change(s)}>{s}</button>
        ))}
      </div>
      <button className="wf-button-sm" type="submit" disabled={!prompt.trim() || pending || Boolean(blocked)}>
        {pending ? "Envoi…" : "Appliquer"}
      </button>
      <p className="wf-muted wf-small">
        Interprétation locale par règles, sans IA : couleur, vieillissement, étages, sons.
        Seul cet objet change.
      </p>
      {blocked && <p className="wf-muted wf-small">{blocked}</p>}
      {message && <p className="wf-small" role="status">{message}</p>}
      {error && (
        <div className="wf-small wf-edit-error" role="alert">
          {error.text}
          {error.supported && <ul>{error.supported.map((s) => <li key={s}>{s}</li>)}</ul>}
        </div>
      )}
    </form>
  );
}
