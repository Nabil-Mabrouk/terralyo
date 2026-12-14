import { useEffect, useRef, useState, type FormEvent } from "react";
import { DEMO, InterpreterPicker, LOCAL, validChoice, type InterpretChoice } from "./Agent";
import { Link, useNavigate } from "react-router-dom";
import SEO from "../../../components/seo/SEO";
import { useAuth } from "../../../context/AuthContext";
import { WFApiError, wfApi, type CatalogueItem, type WorldSummary } from "../api/client";
import { AddressCreate } from "./RealPlace";
import "./studio.css";

export default function WorldsPage() {
  const { user, loading } = useAuth();
  const navigate = useNavigate();
  const [worlds, setWorlds] = useState<WorldSummary[] | null>(null);
  const [assets, setAssets] = useState<CatalogueItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [prompt, setPrompt] = useState("");
  const [mode, setMode] = useState<"prompt" | "address">("prompt");
  const [busy, setBusy] = useState(false);
  const [choice, setChoice] = useState<InterpretChoice>({ interpreter: LOCAL, maximum: "0.20" });
  // One idempotency key per intent: a double click or a retry never creates two worlds.
  const intentKey = useRef(crypto.randomUUID());

  useEffect(() => {
    if (!user) return;
    wfApi
      .listWorlds()
      .then((r) => setWorlds(r.items))
      .catch((e: unknown) => setError(e instanceof WFApiError ? e.message : String(e)));
    wfApi.assets().then((r) => setAssets(r.items)).catch(() => setAssets([]));
  }, [user]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!prompt.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const created = choice.interpreter === DEMO
        ? await wfApi.createWorld(prompt.trim(), intentKey.current)
        : await wfApi.createInterpretedWorld(prompt.trim(), intentKey.current,
          choice.interpreter === LOCAL ? null : choice.interpreter, choice.maximum);
      intentKey.current = crypto.randomUUID();
      navigate(`/studio/${created.world_id}`);
    } catch (e) {
      setError(e instanceof WFApiError ? `${e.message} (${e.code})` : String(e));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <div className="wf-page"><p className="wf-muted">Chargement…</p></div>;
  if (!user) {
    return (
      <div className="wf-page">
        <SEO title="Studio" noindex />
        <h1>Studio terralyo</h1>
        <p className="wf-muted">Le studio est réservé aux comptes autorisés pendant la phase de développement.</p>
        <Link className="wf-button" to="/login">Se connecter</Link>
      </div>
    );
  }

  return (
    <div className="wf-page">
      <SEO title="Studio" noindex />
      <h1>Studio terralyo</h1>
      <div className="wf-mode" role="tablist" aria-label="Type de monde">
        <button role="tab" aria-selected={mode === "prompt"} className={mode === "prompt" ? "wf-sel" : ""}
          onClick={() => setMode("prompt")}>Monde imaginaire</button>
        <button role="tab" aria-selected={mode === "address"} className={mode === "address" ? "wf-sel" : ""}
          onClick={() => setMode("address")}>Lieu réel (adresse)</button>
      </div>
      {mode === "address" && <AddressCreate onCreated={(id) => navigate(`/studio/${id}`)} />}
      {mode === "prompt" && <form className="wf-create" onSubmit={submit}>
        <label htmlFor="wf-prompt">Décris un monde</label>
        <textarea
          id="wf-prompt"
          value={prompt}
          maxLength={4000}
          rows={3}
          placeholder="Village de pêcheurs méditerranéen au coucher du soleil"
          onChange={(e) => setPrompt(e.target.value)}
        />
        <div className="wf-create-row">
          <InterpreterPicker value={choice} onChange={setChoice} />
          <button className="wf-button" type="submit" disabled={busy || !prompt.trim() || !validChoice(choice)}>
            {busy ? "Création…" : "Créer"}
          </button>
        </div>
      </form>}
      {error && <p className="wf-error" role="alert">{error}</p>}
      <h2>Mes mondes</h2>
      {worlds === null && !error && <p className="wf-muted">Chargement…</p>}
      {worlds?.length === 0 && <p className="wf-muted">Aucun monde pour l'instant.</p>}
      <ul className="wf-world-list">
        {worlds?.map((w) => (
          <li key={w.world_id}>
            <Link to={`/studio/${w.world_id}`}>
              <strong>{w.name}</strong>
              <span className="wf-muted">
                {w.created_at ? new Date(w.created_at).toLocaleString() : ""}
                {w.input_mode === "address" ? " · lieu réel" : ` · graine ${w.seed}`}
                {w.input_mode === "fork" ? " · copie" : ""}
                {w.branch?.active_run_id ? " · construction en cours" : ""}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <h2>Bibliothèque</h2>
      <p className="wf-muted wf-small">
        Versions immuables partagées par vos mondes : chaque fichier n'est stocké qu'une fois.
      </p>
      {assets?.length === 0 && <p className="wf-muted">Vide : elle se remplit à la première construction.</p>}
      {assets && assets.length > 0 && (
        <table className="wf-assets" data-testid="wf-assets">
          <thead>
            <tr><th>Asset</th><th>Catégorie</th><th>Taille</th><th>Mondes</th><th>Instances</th></tr>
          </thead>
          <tbody>
            {assets.map((a) => (
              <tr key={a.asset_ref}>
                <td className="wf-mono">{a.asset_ref}</td>
                <td>{a.category}</td>
                <td>{(a.asset.size_bytes / 1024).toFixed(1)} Ko</td>
                <td>{a.usage?.worlds ?? 0}</td>
                <td>{a.usage?.instances ?? 0}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
