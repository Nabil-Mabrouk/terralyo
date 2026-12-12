# Guide de personnalisation — terralyo

Ce fichier s'adresse à vous **et** à l'IA qui vous assiste (Claude Code,
Codex, ou autre) une fois ce projet cloné en local. Il dit ce qui vous
appartient, ce qui est châssis, ce qu'il ne faut **jamais** toucher
directement, et quoi vérifier avant de commit/push. Régénéré à chaque
`copier update` — pas un document figé à tenir à jour à la main.

## Cycle de vie de ce projet

1. Généré côté serveur (wizard ou Studio), enregistré dans la flotte,
   déployé une première fois.
2. Vous le clonez en local, personnalisez le layout et ajoutez vos
   fonctionnalités métier avec l'IA de votre choix, committez, poussez.
3. Le push redéclenche automatiquement le pipeline de déploiement déjà en
   place (webhook → redeploy) — rien à faire côté serveur pour ça.

Le point qui compte : votre personnalisation **ne doit jamais casser** le
contrat structurel avec le fleet dashboard (§« Ne touchez jamais »
ci-dessous) — c'est ce contrat qui permet au dashboard de continuer à
suivre correctement ce projet et au déploiement de se dérouler sans
accroc, quoi que vous ayez changé par ailleurs.

## À vous — personnalisation attendue

Pour une landing avec un style artistique, lire d'abord la skill livrée dans
`.agents/skills/gitsky-design/SKILL.md` (également accessible depuis
`.claude/skills/gitsky-design/SKILL.md`). Le brief `design/brief.md`, les décisions
`design/decisions.md`, `frontend/src/design/project.json` et
`frontend/src/design/project.css` appartiennent au projet et sont protégés de
`copier update`. Les composants de style et leur catalogue restent châssis.
La configuration `design.style: legacy` conserve la landing historique.

- `frontend/src/components/layout/Navbar.tsx` et
  `frontend/src/components/layout/Footer.tsx` — générés avec des valeurs
  par défaut minimales (Chap 24), à votre charge de les personnaliser
  (design, liens, marque).
- `frontend/src/domain/routes.tsx` (et vos pages sous `frontend/src/domain/`)
  — les routes de vos pages métier, équivalent frontend de
  `app/domain/routers.py`. Jamais réécrit par `copier update`. N'ajoutez
  **jamais** de route dans `frontend/src/App.tsx`, qui est châssis : déclarez
  vos `<Route>` (chemins relatifs) dans le fragment `domainRoutes`, rendu
  dans le shell du site (Navbar/Footer, redirection « mot de passe à changer »).
- `frontend/src/pages/Landing.tsx` — l'assemblage de la page d'accueil
  (toujours affichée à `/`, quels que soient les modules actifs).
- `frontend/src/landing.css` — le style de la landing **et** de `AppShell`
  (Login/Apprendre/Admin réutilisent le même `Navbar`/`Footer`, Chap 24).
- `frontend/src/branding.local.css` — redéfinissez ici `--color-primary`/
  `--font-family-base`/etc. sans toucher `theme.css` (généré depuis le
  branding du Studio, lui reste châssis) : importé après lui, une
  redéfinition ici gagne automatiquement (dernière déclaration de la
  custom property sur `:root`, pas de `!important` requis).
- `app/domain/models.py` et `app/domain/routers.py` — le seul emplacement
  conçu pour votre logique métier ; survit à `copier update` par
  construction (rien dans le template ne les régénère après le scaffold
  initial). **Une inscription métier se nomme toujours
  `POST /api/<nom>/register`** (un seul segment, ex. `/api/fynd/register`) :
  c'est ce chemin que Traefik limite à 5 req/min par IP en production. Sous
  un autre nom, la création de comptes ne serait limitée par rien.
- `requirements.domain.txt` et `apt.domain.txt` — vos dépendances métier,
  Python et paquets système Debian (ex. `ffmpeg`). Lues par le `Dockerfile`
  du châssis (production et développement), jamais réécrites par
  `copier update`. **N'ajoutez jamais** de dépendance dans `requirements.txt`
  ni dans le `Dockerfile` : ils sont châssis. Chaque paquet pèse sur la RAM et
  l'image d'un serveur partagé par toute la flotte : seulement le nécessaire.
- Fichiers persistants (uploads, médias) : écrivez-les sous `/data`
  (`GITSKY_DATA_DIR`). **Ce projet n'a pas
  de volume de données** : tout fichier écrit sous `/data` peut être perdu à
  un redéploiement et n'est pas visible du worker. Demandez à l'opérateur
  d'activer `project.data_volume` avant de stocker des fichiers.
- `alembic/domain/versions/` — les migrations de vos modèles métier.
  `create_all` ne tourne qu'en développement : sans migration, une table
  métier n'existe **jamais** en production. Après chaque modification de
  `app/domain/models.py` : `alembic -n domain revision --autogenerate -m "..."`,
  relisez le script, puis poussez (le service `migrate` l'applique, en
  dernier, après core et modules).
- `app/domain/worker_cycle.py` (si `MODULE_WORKER` actif) — le cycle métier
  périodique (allocation, décisions, génération, etc.) ; le châssis
  (`app/modules/worker/`) fournit la boucle et l'arrêt propre, jamais la
  logique. Voir `MODULES.md`.
- Tout nouveau fichier que vous ajoutez.

## Châssis — partagé, mis à jour par `copier update`

Le reste de `app/modules/` et de `frontend/src/` (composants de blocs
Studio, pages admin, etc.) est propagé/fusionné à chaque mise à jour du
template. L'éditer directement est possible — c'est accepter de résoudre
un conflit de fusion à chaque `copier update` futur, un choix à faire les
yeux ouverts, pas par défaut. Voir [`MODULES.md`](MODULES.md) pour les
points d'extension réels de chaque module actif sur ce projet.

## Ne touchez jamais directement

Ces éléments forment le contrat structurel avec le fleet dashboard — les
modifier casse le suivi de ce projet dans la flotte ou son déploiement,
pas seulement son propre fonctionnement :

- La forme de `GET /health` et son champ `modules` (`app/core/main.py`) —
  c'est ce que le fleet dashboard interroge pour savoir si ce projet est
  disponible et quels modules il a actifs.
- Les labels Traefik et les noms de conteneurs (`docker-compose.yml`,
  `Dockerfile`) — `terralyo_backend`/`_frontend`/`_db` sont
  attendus tels quels par les scripts de déploiement/cycle de vie de la
  flotte.
- `.env` et `.env.local` — gérés par `scripts/toggle_module.sh` et les
  scripts `scripts/rotate_*.sh`, jamais édités à la main pour leur
  structure (une valeur ponctuelle, oui ; retirer/renommer une clé, non).
- `MODULE_FLAGS` dans `app/core/config.py` — le catalogue de modules lui-
  même.

## Avant de commit/push

```bash
cd frontend && npm run typecheck && npm run test && npm run build
```

Si vous avez touché `app/domain/` : ajoutez et lancez vos propres tests
(`pytest`) — ce dossier n'a pas de suite de tests fournie par le template,
c'est la vôtre à construire. Si vous avez touché `Dockerfile` ou
`requirements.txt` : `docker compose build` en local avant de pousser.

## Appels LLM — proxy partagé de la flotte

Aucune clé de fournisseur (Anthropic, OpenAI, Groq…) dans ce projet : tout
appel LLM passe par le `llm-proxy` partagé (LiteLLM, compatible OpenAI).

- **Variables** (`.env.local`, posées par l'opérateur, jamais commitées) :
  `LLM_PROXY_URL=http://llm-proxy:4000` et `LLM_PROXY_TOKEN` — un jeton
  **propre à ce projet**, avec un budget et une liste de modèles autorisés,
  émis par `shared_services/scripts/llm-proxy-keys.sh create-key`.
- **Réseau** : le `backend` joint le proxy via `shared-services-net`, le
  `worker` via `llm-net` (réseau où seul le proxy est branché). Même jeton,
  donc même budget, pour les deux.
- **Client** : appelez le proxy directement depuis `app/domain/` avec le SDK
  `openai` ou `httpx` (`base_url=LLM_PROXY_URL`, `api_key=LLM_PROXY_TOKEN`).
  `app/modules/agentic/llm_client.py` ne renvoie que du texte : ne l'utilisez
  pas pour les `tools`/`tool_calls`.
- **Modèles** : `GET /v1/models` avec le jeton du projet liste exactement les
  modèles autorisés — c'est la source de vérité, n'en codez aucun en dur
  sans l'y avoir vu.
- **Coût et budget** : `GET /key/info` (même jeton) donne la dépense et le
  budget restant ; budget épuisé = erreur HTTP 400 `budget_exceeded`, à
  traiter comme un arrêt propre, pas comme une panne à réessayer.

## Référencement (SEO) — Chap 10

Le châssis fournit le socle ; le contenu et les pages publiques sont à vous.

- **Identité du site** : `project.title`, `project.tagline`,
  `project.description` et `project.og_image` (`.copier-answers.yml`,
  modifiés par l'opérateur puis `copier update`) alimentent le `<title>`, la
  description et l'Open Graph d'`index.html` — ce que voient les robots sans
  JavaScript et les aperçus de partage. Actuellement : titre
  « terralyo », **aucune description :
  demandez à l'opérateur d'en poser une**.
- **Chaque page publique** que vous créez déclare son titre (et si possible
  sa description) avec le composant du châssis :
  `import SEO from "../components/seo/SEO";` puis
  `<SEO title="Le classement" description="Les 50 titres les plus écoutés." />`.
  Le nom du site est ajouté automatiquement. N'écrivez jamais `document.title`
  ni de balise `<meta>` à la main : le composant remet les valeurs à chaque
  navigation et les vôtres seraient écrasées ou dupliquées.
- **Pages privées** : `/admin`, `/login`, `/account`, `/change-password`,
  `/forgot-password`, `/reset-password`, `/invite` reçoivent `noindex`
  automatiquement. Toute autre page privée que vous créez : `<SEO noindex />`.
- **Sitemap** : déclarez vos pages publiques dans `app/domain/seo.py`
  (`public_paths(db)`, fichier à vous) — sinon les moteurs ne les découvrent
  pas. `robots.txt` et `sitemap.xml` sont servis par le châssis sur le domaine
  public ; ne les recréez pas dans `frontend/public/`.
- **Contenu** : un vrai `<h1>` par page, du texte réel sur la landing (une
  landing de quelques mots ne sera jamais bien classée).

## Contrat de déploiement

Un push sur la branche de déploiement redéclenche l'auto-deploy (webhook
GitHub). `copier update` reste la façon de récupérer les futurs correctifs
du châssis — un conflit de fusion sur un fichier que vous avez
personnalisé est **attendu**, pas un signe que quelque chose est cassé.
