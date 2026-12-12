import { useEffect, useRef, useState } from "react";
import { WFApiError, wfApi } from "../api/client";
import {
  ACTION_LABEL, BUTTON_ACTIONS, DEFAULT_SETTINGS, buttonLabel, keyLabel, loadSettings, saveSettings,
  type ButtonAction, type InputSettings,
} from "../runtime/input";
import { PlayRuntime, type PlayHud } from "../runtime/playRuntime";
import type { PlayState } from "../runtime/playSave";

interface Props {
  worldId: string;
  branchId: string;
  stableRevisionId: string; // stable head when play mode opened
  latestStableId: string | null; // live stable head (may move while playing)
  revisionLabel: (revisionId: string) => string;
  onExit: () => void;
}

type Phase = "loading" | "ready" | "playing" | "error";

export default function PlayView({ worldId, branchId, stableRevisionId, latestStableId, revisionLabel, onExit }: Props) {
  const hostRef = useRef<HTMLDivElement>(null);
  const runtimeRef = useRef<PlayRuntime | null>(null);
  const [phase, setPhase] = useState<Phase>("loading");
  const [error, setError] = useState<string | null>(null);
  const [hud, setHud] = useState<PlayHud | null>(null);
  const [save, setSave] = useState<{ revision_id: string; state: PlayState; updated_at: string | null } | null>(null);
  const [notes, setNotes] = useState<string[]>([]);
  const [status, setStatus] = useState<string | null>(null);
  const [sound, setSound] = useState(true);
  const [settings, setSettings] = useState<InputSettings>(() => loadSettings());
  const [showControls, setShowControls] = useState(false);
  const [busy, setBusy] = useState(false);

  // Runtime lifecycle + initial stable snapshot (never the preview head).
  useEffect(() => {
    if (!hostRef.current) return;
    let cancelled = false;
    const runtime = new PlayRuntime(hostRef.current, wfApi.blob, setHud, settings);
    runtimeRef.current = runtime;
    if (import.meta.env.DEV) (window as unknown as { __wfPlay?: unknown }).__wfPlay = runtime.debug();
    (async () => {
      try {
        const [snapshot, existing] = await Promise.all([
          wfApi.snapshot(worldId, branchId, stableRevisionId),
          wfApi.playSave(worldId, branchId).catch(() => null),
        ]);
        if (cancelled) return;
        await runtime.load(snapshot, null);
        if (cancelled) return;
        setSave(existing);
        setPhase("ready");
      } catch (e) {
        if (cancelled) return;
        setError(e instanceof WFApiError ? e.message : String((e as Error).message ?? e));
        setPhase("error");
      }
    })();
    return () => {
      cancelled = true;
      runtime.dispose();
      runtimeRef.current = null;
      if (import.meta.env.DEV) delete (window as unknown as { __wfPlay?: unknown }).__wfPlay;
    };
    // settings are pushed separately; the runtime lives as long as the view.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [worldId, branchId, stableRevisionId]);

  useEffect(() => {
    const runtime = runtimeRef.current;
    if (runtime) runtime.input.settings = settings;
    saveSettings(settings);
  }, [settings]);

  async function start(useSave: boolean) {
    const runtime = runtimeRef.current;
    if (!runtime) return;
    // Same user gesture: audio unlock + pointer lock.
    runtime.setSound(sound);
    runtime.requestLock();
    if (useSave && save) {
      setBusy(true);
      try {
        const current = await wfApi.snapshot(worldId, branchId, runtime.revisionId ?? stableRevisionId);
        const result = await runtime.load(current, save.state);
        setNotes(result.notes);
      } finally {
        setBusy(false);
      }
    }
    runtime.setPaused(false);
    setPhase("playing");
  }

  function resume() {
    const runtime = runtimeRef.current;
    if (!runtime) return;
    runtime.requestLock();
    runtime.setPaused(false);
    setShowControls(false);
  }

  async function saveNow(): Promise<boolean> {
    const runtime = runtimeRef.current;
    const state = runtime?.currentState();
    if (!runtime || !state || !runtime.revisionId) return false;
    try {
      const saved = await wfApi.putPlaySave(worldId, branchId, runtime.revisionId, state);
      setSave(saved);
      setStatus(`Partie sauvegardée (${revisionLabel(saved.revision_id)}).`);
      return true;
    } catch (e) {
      setStatus(`Sauvegarde impossible : ${e instanceof WFApiError ? e.message : String(e)}`);
      return false;
    }
  }

  async function adopt() {
    const runtime = runtimeRef.current;
    if (!runtime || !latestStableId) return;
    setBusy(true);
    try {
      const next = await wfApi.snapshot(worldId, branchId, latestStableId);
      const result = await runtime.adopt(next);
      if (result.ok) {
        setNotes(result.notes);
        setStatus(`Version ${revisionLabel(latestStableId)} adoptée${result.respawned ? " — retour au point d'apparition" : ""}.`);
      } else {
        setStatus(`Nouvelle version refusée, l'ancienne est conservée : ${result.reason}`);
      }
    } catch (e) {
      setStatus(`Adoption impossible : ${e instanceof WFApiError ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  async function exit() {
    if (phase === "playing") await saveNow();
    onExit();
  }

  function toggleSound() {
    runtimeRef.current?.setSound(!sound);
    setSound(!sound);
  }

  const playing = hud?.revisionId ?? stableRevisionId;
  const newer = latestStableId && latestStableId !== playing ? latestStableId : null;
  const paused = phase === "playing" && (hud?.paused ?? true);

  return (
    <div className="wf-play" role="application" aria-label="Mode jouer">
      <div ref={hostRef} className="wf-play-host" data-testid="wf-play" data-phase={phase} />
      <div className="wf-play-top">
        <span className="wf-badge wf-badge-succeeded" data-testid="wf-play-revision">
          Stable {revisionLabel(playing)}
        </span>
        {newer && (
          <span className="wf-badge wf-badge-paused" data-testid="wf-play-newer" role="status">
            Nouvelle version stable {revisionLabel(newer)} — adoptez-la en pause
          </span>
        )}
        {hud && (
          <span className="wf-muted wf-small">
            {hud.gamepad
              ? `Manette : ${hud.gamepad.id.slice(0, 40)}${hud.gamepad.mapping === "standard" ? "" : " (disposition non standard)"}`
              : "Clavier / souris"} · {hud.fps} i/s
          </span>
        )}
        <button className="wf-button-sm" onClick={() => void exit()}>Quitter</button>
      </div>

      {phase === "playing" && !paused && (
        <>
          <div className="wf-crosshair" aria-hidden="true" />
          {hud?.prompt && <div className="wf-play-prompt" data-testid="wf-play-prompt">{hud.prompt}</div>}
          {hud?.message && <div className="wf-play-message" role="status">{hud.message}</div>}
        </>
      )}
      {phase === "playing" && (
        <div className="wf-play-inventory" data-testid="wf-play-inventory" aria-live="polite">
          Inventaire : {hud?.inventory.length ? hud.inventory.join(", ") : "vide"}
        </div>
      )}

      {phase === "loading" && <div className="wf-play-panel">Chargement de la version stable et de la physique…</div>}
      {phase === "error" && (
        <div className="wf-play-panel" role="alert">
          <p>{error}</p>
          <button className="wf-button-sm" onClick={onExit}>Retour au studio</button>
        </div>
      )}
      {phase === "ready" && (
        <div className="wf-play-panel">
          <h2>Jouer — version stable {revisionLabel(stableRevisionId)}</h2>
          <p className="wf-small">
            Les révisions en prévisualisation ne changent pas cette partie. ZQSD / WASD ou flèches pour marcher,
            souris pour regarder, {keyLabel(settings.keys.interact[0] ?? "KeyE")} pour interagir,
            Espace pour sauter, Maj pour courir, Échap pour la pause. Manette : stick gauche / droit, A interagir,
            X ramasser, Y sauter, gâchette droite courir, Start pause.
          </p>
          <label className="wf-small"><input type="checkbox" checked={sound} onChange={() => setSound(!sound)} /> Son</label>
          <div className="wf-play-actions">
            {save && (
              <button className="wf-button" data-testid="wf-play-continue" disabled={busy} onClick={() => void start(true)}>
                Reprendre la sauvegarde ({revisionLabel(save.revision_id)})
              </button>
            )}
            <button className="wf-button" data-testid="wf-play-start" disabled={busy} onClick={() => void start(false)}>
              {save ? "Nouvelle partie" : "Cliquer pour jouer"}
            </button>
          </div>
        </div>
      )}
      {paused && (
        <div className="wf-play-panel" data-testid="wf-play-pause">
          <h2>Pause</h2>
          {status && <p className="wf-small" role="status">{status}</p>}
          {notes.length > 0 && (
            <ul className="wf-small" data-testid="wf-play-notes">{notes.map((n) => <li key={n}>{n}</li>)}</ul>
          )}
          <div className="wf-play-actions">
            <button className="wf-button" onClick={resume}>Reprendre</button>
            <button className="wf-button-sm" data-testid="wf-play-save" onClick={() => void saveNow()}>Sauvegarder</button>
            {newer && (
              <button className="wf-button-sm" data-testid="wf-play-adopt" disabled={busy} onClick={() => void adopt()}>
                Adopter la version {revisionLabel(newer)}
              </button>
            )}
            <button className="wf-button-sm" aria-pressed={sound} onClick={toggleSound}>{sound ? "Couper le son" : "Activer le son"}</button>
            <button className="wf-button-sm" aria-expanded={showControls} onClick={() => setShowControls(!showControls)}>Contrôles</button>
            <button className="wf-button-sm" onClick={() => void exit()}>Sauvegarder et quitter</button>
          </div>
          {showControls && (
            <ControlsPanel settings={settings} onChange={setSettings}
              capture={(cb) => runtimeRef.current?.input.captureNext(cb)}
              mapping={hud?.gamepad?.mapping} />
          )}
        </div>
      )}
    </div>
  );
}

function ControlsPanel({ settings, onChange, capture, mapping }: {
  settings: InputSettings;
  onChange: (s: InputSettings) => void;
  capture: (cb: (code: { key?: string; button?: number }) => void) => void;
  mapping: string | undefined;
}) {
  const [waiting, setWaiting] = useState<string | null>(null);

  function remap(action: ButtonAction, device: "key" | "pad") {
    setWaiting(`${action}:${device}`);
    capture((code) => {
      setWaiting(null);
      const next = structuredClone(settings);
      if (device === "key" && code.key) next.keys[action] = [code.key];
      else if (device === "pad" && code.button !== undefined) next.pad[action] = [code.button];
      else return;
      onChange(next);
    });
  }

  return (
    <div className="wf-play-controls" data-testid="wf-play-controls">
      <table className="wf-small">
        <thead><tr><th>Action</th><th>Clavier</th><th>Manette</th></tr></thead>
        <tbody>
          {BUTTON_ACTIONS.map((action) => (
            <tr key={action}>
              <td>{ACTION_LABEL[action]}</td>
              <td>
                <button className="wf-chip" onClick={() => remap(action, "key")}>
                  {waiting === `${action}:key` ? "Appuyez sur une touche…" : settings.keys[action].map(keyLabel).join(" / ")}
                </button>
              </td>
              <td>
                <button className="wf-chip" onClick={() => remap(action, "pad")}>
                  {waiting === `${action}:pad` ? "Appuyez sur un bouton…" : settings.pad[action].map((b) => buttonLabel(b, mapping)).join(" / ")}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <label className="wf-small">
        Zone morte des sticks : {settings.deadzone.toFixed(2)}
        <input type="range" min={0} max={0.5} step={0.01} value={settings.deadzone}
          onChange={(e) => onChange({ ...settings, deadzone: Number(e.target.value) })} />
      </label>
      <label className="wf-small">
        Sensibilité souris
        <input type="range" min={0.0008} max={0.006} step={0.0002} value={settings.lookSensitivity}
          onChange={(e) => onChange({ ...settings, lookSensitivity: Number(e.target.value) })} />
      </label>
      <label className="wf-small">
        <input type="checkbox" checked={settings.invertY} onChange={() => onChange({ ...settings, invertY: !settings.invertY })} />
        Inverser l'axe vertical
      </label>
      <button className="wf-button-sm" onClick={() => onChange(structuredClone(DEFAULT_SETTINGS))}>Réinitialiser</button>
    </div>
  );
}
