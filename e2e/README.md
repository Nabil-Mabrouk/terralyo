# E2E terralyo (Playwright)

Paquet séparé pour ne pas toucher au `package.json` du châssis. Lance les parcours M1 à M4, et M6 en opt-in, contre une pile locale réelle : API, worker, Vite, PostgreSQL.

## Pré-requis
- PostgreSQL local jetable (ex. `docker run -d --name terralyo-wf-testdb -e POSTGRES_USER=wf -e POSTGRES_PASSWORD=wf -p 55432:5432 postgres:16.3-alpine`, base `wf_e2e`).
- Un fichier d'environnement **hors dépôt** contenant `DATABASE_URL` (asyncpg, localhost uniquement), `ENVIRONMENT=development`, `MODULE_WORKER=true`, `FRONTEND_URL=http://localhost:5173`, `PROJECT_NAME=terralyo`, `PYTHONPATH=.` et `E2E_ADMIN_PASSWORD`.

## Lancer
Depuis la racine, avec cet environnement chargé :
```sh
python e2e/scripts/prepare_db.py                       # migrations + admin (refuse une base non locale)
python -m uvicorn app.core.main:app --port 8000        # API
python -m app.modules.worker.runner                    # worker (sert la file wf_tasks)
cd frontend && VITE_API_URL=http://localhost:8010 npx vite --port 5173 --strictPort
cd e2e && npm ci && npx playwright install chromium && npx playwright test
```
Pour `m3-supervision.spec.ts`, lancer l'API **et** le worker avec `WF_DIAGNOSTICS=true WF_MOCK_PROVIDERS=true WF_HEARTBEAT_SECONDS=3 WF_SUMMARY_SECONDS=8 WF_SILENCE_SECONDS=5`. Les cadences courtes font tenir la supervision en moins d'une minute. Le fournisseur synthétique n'est enregistré que hors production et n'est jamais appelé en LOCAL_ONLY. La vérification aux cadences réelles (30 s, 120 s, 90 s) et le test de crash (worker et API tués) sont décrits dans `docs/world-factory/development/STATUS.md`.

`m4-play.spec.ts` (AT-09) joue la version stable avec Rapier : marche au clavier, mur, porte, lanterne, fontaine (son spatial), pause, sauvegarde et reprise, isolation des prévisualisations et adoption d'une nouvelle stable en pause, manette **synthétique** (disposition standard injectée dans `navigator.getGamepads`) avec remapping. Aucune manette physique n'est testée ici. Les sondes `window.__wfPlay` (téléportation, état) n'existent qu'en build de développement. Le rendu WebGL headless est logiciel (quelques images par seconde) : le jeu rattrape le temps réel jusqu'à 0,25 s par image, et les appuis manette du test sont maintenus plusieurs images.

Au premier lancement de Vite, la découverte de Rapier (`@dimforge/rapier3d-compat`, importé à la demande) déclenche une ré-optimisation des dépendances : relancer le test si le mode jouer reste « chargement » à la toute première passe.

Si `localhost` ne joint plus le conteneur PostgreSQL (Docker Desktop, IPv6), utiliser `127.0.0.1` dans `DATABASE_URL`.

Le front parle à `:8010`, un proxy TCP ouvert par les tests (`tests/netcut.ts`) qui relaie vers `:8000` et peut couper les connexions pour le test de reconnexion (`setOffline` ne coupe pas un flux SSE déjà ouvert).

`m6-address.spec.ts` (AT-02, test réel) n'est lancé qu'avec `E2E_GEO_LIVE=1` : il appelle les vrais services IGN (géocodage, BD TOPO, RGE ALTI). Il couvre une recherche ambiguë (« rue de la paix », aucun candidat présélectionné), le choix de la Place du Capitole à Toulouse, la construction en direct, l'attribution et la provenance d'un bâtiment dans l'inspecteur. L'API doit avoir accès à Internet. La version hors ligne (fixture synthétique) est couverte par `tests/domain/test_m6.py`.

Les captures sont écrites dans `docs/world-factory/development/evidence/M1/` à `…/M6/`.

Chaque passe crée environ quatre mondes ; le quota est de 50 par tenant (`WF_MAX_WORLDS_PER_TENANT`). Recréer la base jetable quand il approche : `docker exec terralyo-wf-testdb dropdb -U wf wf_e2e && docker exec terralyo-wf-testdb createdb -U wf wf_e2e`, puis relancer `prepare_db.py`.
