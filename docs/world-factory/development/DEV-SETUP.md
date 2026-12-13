# Reprendre le développement de terralyo (World Factory)

À lire par toute personne ou tout agent (Claude Code, Codex…) qui reprend le projet depuis un clone GitHub. Ce guide dit où sont les choses, comment monter l'environnement local, comment vérifier, et ce qui n'est **pas** dans le dépôt.

## 1. Ordre de lecture
1. `CLAUDE.md`, `AGENTS.md`, `MODULES.md` (racine) : règles du châssis GitSky. Ce qui vous appartient, ce qu'il ne faut jamais toucher, les vérifications avant push.
2. `docs/world-factory/AGENTS.md` : règles permanentes du produit (budget, droits, révisions, preuves).
3. `docs/world-factory/development/STATUS.md` : état réel, journal de chaque session (commandes, résultats, limites).
4. `docs/world-factory/development/BACKLOG.md` : la suite. M6 (adresse → lieu réel, D030–D032) est livré ; le prochain jalon est **M7** (agent runtime, prompts CREATE/MODIFY).
5. Les ADR `docs/world-factory/development/ADR-terralyo-000*.md` : les décisions techniques de M1 à M6.
6. `design/decisions.md` : les choix de la landing.
7. La spécification : `docs/world-factory/docs/` (V2 prioritaire), `contracts/`, et les skills indexés dans `SKILLS.md`.

## 2. Où est le code
| Domaine | Chemin |
|---|---|
| API, worker, superviseur | `app/domain/worldfactory/` (routes sous `/api/wf/v1`, tables `wf_*`) |
| Inscription des routers | `app/domain/routers.py` |
| Migrations du domaine | `alembic/domain/versions/` (chaîne `alembic -n domain`) |
| Runner et scripts Blender | `app/domain/worldfactory/blender/` |
| Agent distant (PC) | `app/domain/worldfactory/agent.py` + `agent_requirements.txt` (hors image serveur) |
| Studio, runtime three.js, jeu | `frontend/src/domain/worldfactory/` |
| Landing immersive | `frontend/src/domain/landing/`, assemblée par `frontend/src/pages/Landing.tsx` |
| Routes frontend | `frontend/src/domain/routes.tsx` (jamais `App.tsx`) |
| Tests backend | `tests/domain/` |
| E2E Playwright | `e2e/` (voir `e2e/README.md`) |

## 3. Pré-requis
- Python 3.12 ou plus (l'image de production est en 3.12) : `python -m venv .venv`, puis `pip install -r requirements.txt -r requirements.domain.txt`.
- Node 22 ou plus (l'image de production utilise Node 24) : `npm ci` dans `frontend/`, et dans `e2e/` pour les E2E.
- Docker, pour un PostgreSQL jetable :
  ```sh
  docker run -d --name terralyo-wf-testdb -e POSTGRES_USER=wf -e POSTGRES_PASSWORD=wf -p 55432:5432 postgres:16.3-alpine
  docker exec terralyo-wf-testdb createdb -U wf wf_test
  docker exec terralyo-wf-testdb createdb -U wf wf_e2e
  ```
  Sous Windows, écrire `127.0.0.1` plutôt que `localhost` dans les URL : en IPv6, les connexions sont coupées.

## 4. Fichier d'environnement local (hors dépôt, à créer)
À charger avant de lancer l'API, le worker ou les E2E. Ne jamais le committer.
```
DATABASE_URL=postgresql+asyncpg://wf:wf@127.0.0.1:55432/wf_e2e
ENVIRONMENT=development
MODULE_WORKER=true
FRONTEND_URL=http://localhost:5173
PROJECT_NAME=terralyo
PYTHONPATH=.
E2E_ADMIN_PASSWORD=<choisi localement>
```
Les réglages World Factory sont lus avec le préfixe `WF_` (`app/domain/worldfactory/config.py`), par exemple `WF_MIN_ROLE` (admin par défaut) et `WF_BLENDER_PATH`.

## 5. Migrations et lancement
```sh
python e2e/scripts/prepare_db.py      # toutes les chaînes de migrations, plus un admin (E2E_ADMIN_EMAIL, admin@terralyo-e2e.dev par défaut) ; refuse une base non locale
# à la main, sur une base vierge : alembic upgrade head, puis alembic -n domain upgrade head (PYTHONPATH=.)
python -m uvicorn app.core.main:app --port 8000
python -m app.modules.worker.runner   # sert la file wf_tasks
cd frontend && VITE_API_URL=http://localhost:8000 npx vite --port 5173
```
Le studio est à `/studio`. Il faut être connecté avec un rôle au moins égal à `WF_MIN_ROLE` ; le lien « Studio » de la barre apparaît alors.

## 6. Vérifications avant chaque push
- Backend :
  - `pytest tests/domain` tourne sur SQLite par défaut ;
  - pour PostgreSQL, ajouter `WF_TEST_DATABASE_URL=postgresql+asyncpg://wf:wf@127.0.0.1:55432/wf_test` ;
  - avec `WF_BLENDER_PATH`, le test de calibration lance le vrai Blender ;
  - les tests M6 sont hors ligne (fixture IGN synthétique). Le test réel contre l'IGN est opt-in : `WF_GEO_LIVE=1 pytest tests/domain/test_m6_live.py` (Place du Capitole ; rapport JSON si `WF_GEO_LIVE_REPORT=<chemin>`).
- Migrations : sur une base vierge, faire upgrade, downgrade puis upgrade de la dernière migration (`0006_wf` à M6), et `alembic -n domain check`.
- Frontend : `npm run typecheck`, `npm run test`, `npm run build` dans `frontend/`.
  - Sous Windows, lancer vitest depuis PowerShell : il échoue sous Git Bash.
  - 3 échecs de châssis connus dans `App.test.tsx` (ils cherchent « Bienvenue »).
- E2E : voir `e2e/README.md`. La marge du test « stable head » est faible sur une petite machine.
- Mettre à jour `STATUS.md` (entrée de session : livré, commandes, résultats, limites), puis les ADR et les preuves sous `evidence/`.

## 7. Lieux réels (M6)
- Sources : IGN Géoplateforme (`data.geopf.fr`), sans clé, sous Licence Ouverte 2.0. Seul `app/domain/worldfactory/geo/fetch.py` sort sur le réseau, vers cet hôte uniquement.
- `WF_GEO_NETWORK=false` coupe tout appel sortant (création d'un lieu réel : 503).
- Dépendances `pyproj` et `shapely` dans `requirements.domain.txt`.
- Décisions : `ADR-terralyo-0006`. Ne viser que des lieux publics dans les tests réels.

## 7 bis. Blender (M5)
- Version épinglée : **Blender 4.5.17 LTS**, archive portable officielle à télécharger sur `download.blender.org/release/Blender4.5/`.
  - Le runner refuse toute autre version.
  - Indiquer l'exécutable dans `WF_BLENDER_PATH`.
- Seul le **bundle approuvé** est exécuté : il s'agit des scripts `app/domain/worldfactory/blender/scripts/*.py`, dont le hash est figé dans `registry.py` (`APPROVED_BUNDLE_SHA256`).
- Pour modifier un script, il faut le relire et le tester, puis mettre le hash à jour :
  ```sh
  python -c "from app.domain.worldfactory.blender import registry; print(registry.bundle_sha256())"
  ```
  Reporter la nouvelle valeur dans `APPROVED_BUNDLE_SHA256` et noter le changement dans `STATUS.md`. Sans cela, `check_bundle()` refuse tout enrichissement.

## 8. Agent distant (Blender et captures sur le PC)
```sh
pip install -r app/domain/worldfactory/agent_requirements.txt
set WF_AGENT_TOKEN=wfw_...                       # créé dans le studio, affiché une seule fois
set WF_BLENDER_PATH=C:\...\blender.exe
python -m app.domain.worldfactory.agent --api http://localhost:8000 --app http://localhost:5173 --name pc --capabilities blender,browser
```
- Le jeton se crée dans le studio, panneau « Détail (Blender) », section workers. Il est lié au tenant et révocable.
- Le navigateur par défaut est Edge (`--channel msedge`). Avec `--channel ""`, l'agent utilise le Chromium de Playwright (`playwright install chromium`).
- **Ne pas lancer l'agent contre la production sans l'accord du propriétaire.**

## 9. Déploiement
- Un push sur `main` déclenche le déploiement automatique sur `terralyo.gitsky.com` (choix du propriétaire).
- Le site sert la SPA ; l'API est sur `https://api.terralyo.gitsky.com`.
  - Contrôle rapide : `/health` répond 200, une route existante sans session répond 401, un chemin inconnu 404.
  - Pendant environ une minute de redéploiement, Traefik répond « 404 page not found » partout, même sur `/health`.

## 10. Ce qui n'est pas dans le dépôt (à demander au propriétaire)
- le fichier d'environnement local et le mot de passe admin E2E (à recréer, voir §4) ;
- l'exécutable Blender (§7) et la base PostgreSQL jetable (§3) ;
- les jetons d'agent et les identifiants admin de production ;
- `.env` et `.env.local` de production (gérés par les scripts du châssis, ne jamais les éditer à la main).
