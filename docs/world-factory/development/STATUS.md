# État du développement — terralyo (World Factory sur châssis GitSky)

- Jalon courant : **M2 livré** (catalogue, retouches locales, rollback, fork) sur la tranche procédurale M1, sans IA. Ni photoréaliste, ni géographique, ni jouable : `Jouer` reste désactivé.
- Mode runtime : LOCAL_ONLY, plafond externe 0 USD ; aucun appel IA, aucune clé dans le dépôt.
- Adaptations au châssis : [ADR-terralyo-0001](ADR-terralyo-0001-chassis.md). Les règles du châssis (`AGENTS.md`, `MODULES.md` racine) priment.
- Accès : studio `/studio` derrière connexion, `WF_MIN_ROLE=admin`.

## Journal des sessions

### 2026-12-12 — Claude Code (Opus 5.5) — D012–D016 (M2) — statut : gate M2 vérifiée en local
**Livré** (décisions : [ADR-terralyo-0002](ADR-terralyo-0002-m2-catalogue-patches.md))
- Catalogue d'actifs par tenant, versions immuables (409 `version_immutable`), cache de générateur (réemploi avant création), lockfile par révision (`GET …/revisions/{id}/lock`), `GET /assets` (recherche, usage mondes/instances) et `GET /assets/{id}/versions/{v}`.
- Retouches locales `POST …/edits` (portée instance, LOCAL_ONLY) : interpréteur français par règles avec refus explicite ; matériau (surcharge d'instance), hauteur (étages, toiture suit), son (boucle WAV synthétisée, sans Blender), volume ; rapport d'impact typé/spatial avec hashes dérivés avant/après.
- `POST …/rollback` (nouveau commit, contenu identique prouvé par hash), `POST …/fork` (nouveau monde depuis une révision).
- Studio : panneau « Retoucher » avec suggestions, rapport « Dernière retouche » (reconstruit / inchangé / voisins) et « Annuler cette retouche », « Restaurer cette version » et « Dupliquer en nouveau monde » depuis l'historique, son spatial activable, timeline qui suit la tête ; page Studio : « Bibliothèque » (réemploi).
- Correctif SSE : lectures DB protégées de l'annulation (une coupure client cassait une connexion du pool → 500 sur une autre requête ; observé en E2E).

**Commandes réellement exécutées et résultats**
- `pytest tests/domain` : SQLite 42 passed, 1 skipped ; Postgres local (`WF_TEST_DATABASE_URL`) 43 passed. Dont `tests/domain/test_m2.py` (19) : réemploi 2 mondes (aucun octet reconstruit, 5 blobs pour 2 mondes), immutabilité, non-propagation de v1.1.0, retouche matériau (seuls `materials` changent ; mesh/collision/nav/audio identiques ; autre monde identique), audio (WAV servi, réemployé, aucun Blender), géométrie (collision change, nav non), validations 422/404, 409 stale/busy, idempotence, commit concurrent → échec sans écrasement, rollback (content_hash = cible, historique conservé), fork, isolation tenant.
- `alembic` : upgrade/downgrade/upgrade `0002_wf` sur Postgres, `alembic -n domain check` : aucun écart.
- Front : `npm run typecheck` OK, `npm run build` OK, `npm run test` 162/165 (mêmes 3 échecs châssis `App.test.tsx`).
- `e2e/` Playwright : 4/4, deux passes consécutives (M1 ×3 + `m2-edits.spec.ts`). Preuves `evidence/M2/` : `before-edits.png`, `edit-material.png`, `edit-geometry.png`, `edit-audio.png`, `edit-refused.png`, `restored-v2.png`, `fork-of-v6.png`, `library.png`.

**Coût** : développement inconnu ; runtime 0 USD (aucun appel IA).

**Limites**
- Interprétation des retouches par règles (vocabulaire fermé), pas d'IA avant M7.
- Collision/navigation = descripteurs dérivés (boîtes, emprises) jusqu'à M4 ; aucune rotation gérée par l'analyse d'impact.
- Son : vérifié chargé et attaché (marqueur, source positionnelle) ; écoute réelle non vérifiable en headless.
- Non vérifié en production avant ce push : migration `0002_wf` et worker.

**Prochaines actions** : M3 — superviseur/DAG, worker CPU, ledger de coûts et passerelle modèle (mocks/local) (D017–D021).

### 2026-12-12 — Claude Code (Opus 5.5) — D001–D011 (M0 + M1) — statut : M1 `preview` vérifié en local
**Livré**
- Backend `app/domain/worldfactory/` : tables `wf_*` (migration `alembic/domain/versions/0001_wf…`), tenants personnels + ACL, journal d'événements durable par branche (séquences contiguës, CAS sur `work_head`, `stable_head` séparé), révisions avec manifeste matérialisé et hash canonique, CAS blobs SHA-256 (db/fs) avec références par tenant, file de tâches Postgres (claim `SKIP LOCKED`, bail + fence, reprise, pause/reprise/annulation, superviseur, heartbeat), idempotence, enveloppe d'erreur, SSE avec `Last-Event-ID` et contrôle `resync_required`.
- Générateur déterministe greybox (seed) : terrain 100×100 m, rue 8 m + trottoirs, 5 bâtiments GLB instanciés, toitures enfants, variante d'enduit ; 4 révisions réelles.
- Frontend `frontend/src/domain/worldfactory/` : réducteur TS identique au Python (fixture croisée), client SSE avec reprise, store, pool d'actifs refcount, runtime three.js (calibration 1 m, swap atomique, rendu à la demande), studio (arbre, viewport, tâches, inspecteur, événements, timeline, historique / retour au direct).
- Landing réelle + description SEO (`<SEO>`), image hero = capture réelle du studio.

**Commandes réellement exécutées et résultats**
- `pytest tests/domain` (SQLite) : 22 passed, 1 skipped (le test de claims concurrents exige Postgres).
- `WF_TEST_DATABASE_URL=postgresql+asyncpg://…localhost… pytest tests/domain` (postgres:16.3-alpine local) : 23 passed.
- `alembic` chaîne complète sur Postgres vierge, downgrade/upgrade du domaine, `alembic -n domain check` : aucun écart modèle/migration.
- `npm run typecheck` : OK. `npm run build` : OK. `npm run test` : 162/165 — les 3 échecs `src/App.test.tsx` (« Bienvenue ») existent à l'identique sur le châssis non modifié.
- `e2e/` Playwright (Chromium, WebGL2 SwiftShader, pile locale réelle API + worker + Vite + Postgres) : 3/3 — construction en direct + rejeu d'historique, coupure réseau pendant le run puis reprise sans trou ni resync, landing 1440/390 px sans débordement. La garde `useInRouterContext` de la landing a été ajoutée après la dernière passe E2E (couverte par les tests unitaires).
- Preuves : `evidence/M1/` (`live-final.png`, `revision-1..3.png`, `revision-4-live.png`, `after-reconnect.png`, `landing-1440.png`, `landing-390.png`, `landing-scrolled-1440.png`).
- Mesure : un run complet sans navigateur se termine en < 1 s ; 12 entités, 18 draw calls, 160 triangles.

**Coût de développement** : inconnu (non observable depuis le CLI). Coût runtime : 0 USD (aucun appel).

**Limites et blocages**
- Non vérifié en production : la migration et le worker tourneront au premier déploiement ; `PROJECT_NAME` vient du `.env` serveur.
- Pas de GPU matériel testé (SwiftShader uniquement) ; pas de profil de performance sur machine cible.
- `/data` sans volume : blobs en base (`WF_BLOB_STORAGE=db`) jusqu'à activation de `project.data_volume`.
- Sous Git Bash (Windows), `vitest` échoue au chargement (« failed to find the current suite ») ; lancer les tests depuis PowerShell.

**Incident de déploiement (corrigé)** : premier push (`b70e06b`) déployé sans routes `/api/wf/v1` — `jsonschema`/`referencing` absents de `requirements.domain.txt` (présents seulement dans le venv local) et le core ignore silencieusement un `ImportError` du routeur métier. Correctif : dépendances épinglées + `tests/domain/test_requirements.py`, qui échoue si un import tiers de `app/domain` n'est pas installé par l'image.

**Prochaines actions** : M2 — catalogue d'actifs, patchs ciblés par entité, cache et reconstruction sélective, fork/rollback (D012–D016).
