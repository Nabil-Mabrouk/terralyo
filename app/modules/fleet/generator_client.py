"""Client du générateur Copier (Chap 27, Phase E) : matérialise un projet
depuis les réponses du wizard de création du fleet dashboard.

`GITSKY_GENERATOR_PATH` doit pointer vers le dossier du générateur — celui qui
contient `copier.yml` (`src/generator` dans ce monorepo ; un checkout du dépôt
`gitsky-template` en déploiement réel, Chap 17 : le générateur est un
sous-module git séparé, pas embarqué dans chaque projet généré). L'image du
fleet dashboard doit l'embarquer (ou le monter) pour que la création de
projet fonctionne — une dépendance d'infra explicite, pas une hypothèse
silencieuse.

Contrairement aux autres clients externes de ce module (github_client.py,
stripe_client.py...), il n'y a PAS de stub dev déterministe ici : « générer un
faux projet sur disque » n'est pas une simulation utile, contrairement à
« renvoyer un faux id de webhook ». Un chemin absent ou invalide lève TOUJOURS
(dev comme prod) — c'est une dépendance d'infra manquante, pas un secret
oublié qu'on peut se permettre de contourner en développement.
"""

import hashlib
import hmac
import json
import os
import re
from pathlib import Path

from app.core.config import MODULE_FLAGS

# Slug DNS-safe : devient un nom de répertoire, un identifiant PostgreSQL
# (après substitution des tirets), un sous-domaine (Chap 1) et potentiellement
# un nom de dépôt GitHub (Chap 26) — un seul format contraignant en amont évite
# une erreur de rendu Jinja ou un rejet de l'API GitHub en aval, plus difficile
# à diagnostiquer pour l'opérateur.
_NAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")


class GeneratorNotConfigured(RuntimeError):
    """GITSKY_GENERATOR_PATH absent ou introuvable — pas de stub possible."""


def is_valid_project_name(name: str) -> bool:
    return bool(_NAME_RE.match(name))


def build_config(
    name: str, modules: dict[str, bool] | None, domain: str = "", workers: int = 0,
    design: dict | None = None,
) -> dict:
    """Assemble le payload `data=` de copier.run_copy (Chap 17 §config.yaml)
    depuis les champs du wizard.

    `modules` attend des clés courtes (sans `module_`), comme `config.yaml` —
    ex. `{"admin": True}`. Toute clé hors du catalogue canonique (MODULE_FLAGS)
    est ignorée plutôt que de lever : le formulaire du wizard ne propose que
    des cases du catalogue, mais un appel API direct avec un flag inconnu ne
    doit pas faire échouer la génération pour autant.
    """
    project: dict = {"name": name}
    if domain:
        project["domain"] = domain
    if workers:
        project["workers"] = workers

    catalog = {flag.removeprefix("module_") for flag in MODULE_FLAGS}
    resolved_modules = {k: bool(v) for k, v in (modules or {}).items() if k in catalog}

    config = {"project": project, "modules": resolved_modules}
    if design is not None:
        config.update(build_design(name, design))
        project["description"] = design.get("description", "").strip()
    return config


def _design_root() -> Path:
    return _template_path() / "template/frontend/src/design"


def design_catalog() -> list[dict]:
    """Le catalogue du générateur installé est l'autorité, pas une liste UI copiée."""
    try:
        entries = json.loads((_design_root() / "catalog.json").read_text("utf-8"))
        return [{key: entry[key] for key in (
            "id", "version", "name", "description", "effects", "default_effects", "thumbnail",
            "name_en", "description_en", "customization",
        ) if key in entry} for entry in entries]
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise GeneratorNotConfigured("Catalogue de styles indisponible sur le générateur installé") from exc


def build_design(name: str, choice: dict) -> dict:
    """Même assemblage sans effet de bord pour l'aperçu et la création réelle."""
    root = _design_root()
    entries = design_catalog()
    selected = next((entry for entry in entries if entry["id"] == choice["style"]
                     and entry["version"] == choice.get("version", 1)), None)
    if not selected:
        raise ValueError("Ce style ou cette version n’est pas disponible. Rechargez la galerie.")
    effects = choice.get("effects", "essential")
    if effects not in selected["effects"]:
        raise ValueError("Ce style ne prend pas en charge les effets demandés.")
    try:
        full_catalog = json.loads((root / "catalog.json").read_text("utf-8"))
        entry = next(e for e in full_catalog if e["id"] == selected["id"] and e["version"] == selected["version"])
        path = (root / entry["starter"]).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("Chemin de style hors catalogue")
        starter = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError, KeyError, StopIteration) as exc:
        raise GeneratorNotConfigured("Le contenu de départ de ce style est indisponible") from exc
    brand = name.strip() or "mon-projet"
    description = choice.get("description", "").strip() or "Une nouvelle idée prend forme. Découvrez son point de départ et les prochaines étapes."

    def personalize(value):
        if isinstance(value, str):
            # Substitution unique : les éventuels marqueurs saisis par l'utilisateur
            # restent du texte, sans interprétation récursive ni templating HTML.
            return re.sub(r"__PROJECT_(NAME|DESCRIPTION)__", lambda m: brand if m[1] == "NAME" else description, value)
        if isinstance(value, list):
            return [personalize(item) for item in value]
        if isinstance(value, dict):
            return {key: personalize(item) for key, item in value.items()}
        return value

    data = personalize(starter)
    appearance = choice.get("appearance")
    if appearance:
        allowed = {slot["key"] for slot in entry.get("customization", {}).get("colors", [])}
        if any(key not in allowed or not re.fullmatch(r"#[0-9a-fA-F]{6}", value)
               for key, value in appearance.get("colors", {}).items()):
            raise ValueError("Couleur invalide : utilisez une couleur hexadécimale à six chiffres du style choisi.")
        if any(appearance.get(key, "default") not in ("default", "sans", "serif", "humanist", "mono")
               for key in ("heading_font", "body_font")):
            raise ValueError("Police inconnue.")
    result = {"design": {"style": selected["id"], "version": selected["version"],
                         "effects": effects, "content": data.get("content", {}), "brief": data["brief"]}}
    if appearance:
        result["design"]["appearance"] = appearance
    if "landing" in data:
        result["landing"] = data["landing"]
    return result


def _template_path() -> Path:
    raw = os.environ.get("GITSKY_GENERATOR_PATH", "")
    if not raw:
        raise GeneratorNotConfigured(
            "GITSKY_GENERATOR_PATH non configuré — impossible de générer un projet"
        )
    path = Path(raw)
    if not (path / "copier.yml").exists():
        raise GeneratorNotConfigured(
            f"GITSKY_GENERATOR_PATH={raw} ne contient pas de copier.yml"
        )
    return path


def generate_project(name: str, config: dict, dest_root: Path) -> Path:
    """Matérialise le projet dans `dest_root/name` via Copier — génère les
    fichiers ET exécute les `_tasks` réelles (`git init`/`add`/`commit`,
    Chap 17) : contrairement aux tests du générateur (`skip_tasks=True`, pour
    rester rapides et déterministes), cette fonction produit un vrai dépôt git
    local avec un premier commit, prêt à être poussé (Chap 26 §premier push).
    """
    template = _template_path()
    dest = dest_root / name

    import copier  # import paresseux : dépend du paquet `copier` en prod,
    # comme `import stripe` dans stripe_client.py — absent des projets qui
    # n'activent pas module_fleet, une image de fleet dashboard doit l'ajouter
    # (Chap 27 §infra), pas un crash au démarrage de tout projet non-fleet.

    copier.run_copy(
        str(template),
        str(dest),
        data=config,
        defaults=True,
        quiet=True,
        unsafe=True,
    )
    return dest


def provision_leads_token(project_dir: Path, project_name: str) -> bool:
    """Calcule et écrit LEADS_COLLECTOR_TOKEN dans .env.local du projet
    généré (module_leads) — SEULE valeur de .env.local dérivable
    automatiquement à la génération (Chap 23 : toutes les autres — GitHub,
    SMTP... — n'ont pas de valeur dérivable et restent du ressort de
    l'opérateur). Formule dupliquée à l'identique dans
    landing_collector.main._derived_token et
    scripts/provision_leads_token.sh — verrouillée par
    test_collector_stats_token.py.

    Renvoie False (sans lever) si COLLECTOR_STATS_TOKEN est absent de
    l'environnement du fleet dashboard lui-même : un projet généré sans ce
    jeton reste fonctionnel pour tout le reste, seul module_leads restera
    inopérant tant que l'opérateur n'aura pas exécuté
    scripts/provision_leads_token.sh dessus (même best-effort que la
    création GitHub dans create_project).
    """
    master = os.environ.get("COLLECTOR_STATS_TOKEN", "")
    if not master:
        return False
    derived = hmac.new(master.encode(), project_name.encode(), hashlib.sha256).hexdigest()
    with (project_dir / ".env.local").open("a", encoding="utf-8") as f:
        f.write(f"LEADS_COLLECTOR_TOKEN={derived}\n")
    return True
