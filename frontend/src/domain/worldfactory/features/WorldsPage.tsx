import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import SEO from "../../../components/seo/SEO";
import { useAuth } from "../../../context/AuthContext";
import { WFApiError, wfApi, type WorldSummary } from "../api/client";
import "./studio.css";

export default function WorldsPage() {
  const { user, loading } = useAuth();
  const navigate = useNavigate();
  const [worlds, setWorlds] = useState<WorldSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  // One idempotency key per intent: a double click or a retry never creates two worlds.
  const intentKey = useRef(crypto.randomUUID());

  useEffect(() => {
    if (!user) return;
    wfApi
      .listWorlds()
      .then((r) => setWorlds(r.items))
      .catch((e: unknown) => setError(e instanceof WFApiError ? e.message : String(e)));
  }, [user]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!prompt.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const created = await wfApi.createWorld(prompt.trim(), intentKey.current);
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
      <form className="wf-create" onSubmit={submit}>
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
          <span className="wf-muted">
            Budget IA : 0 USD — modèles locaux uniquement. Démonstration M1 : le monde est un bloc
            procédural (terrain, rue, 5 bâtiments) ; le prompt n'est pas encore interprété et le mode
            adresse arrive au jalon M6.
          </span>
          <button className="wf-button" type="submit" disabled={busy || !prompt.trim()}>
            {busy ? "Création…" : "Créer"}
          </button>
        </div>
      </form>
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
                {w.created_at ? new Date(w.created_at).toLocaleString() : ""} · graine {w.seed}
                {w.branch?.active_run_id ? " · construction en cours" : ""}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
