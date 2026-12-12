# ADR-terralyo-0001 — Adapter World Factory au châssis GitSky (accepté, 2026-12-12)

## Contexte
Le kit `docs/world-factory/` décrit une plateforme autonome (Nginx, PostGIS, Blender sur le VPS, déploiement contrôlé). terralyo est un projet GitSky : châssis partagé (`app/core`, `app/modules`, compose, Traefik, Postgres `postgres:16.3-alpine`), code métier limité à `app/domain/` et `frontend/src/domain/`, `git push` sur `main` = déploiement public automatique. Les règles du châssis (`AGENTS.md`, `MODULES.md` à la racine) priment en cas de conflit.

## Décisions
| Sujet | Kit | terralyo |
|---|---|---|
| Base géo | PostgreSQL + PostGIS | Postgres du châssis sans PostGIS ; géométrie en GeoJSON/JSONB, calcul géo en Python (décision utilisateur). |
| Blobs CAS | stockage fichiers | `WF_BLOB_STORAGE=db` (bytea) par défaut tant que `/data` n'a pas de volume ; mode `fs` (`GITSKY_DATA_DIR/wf-blobs`, écriture temp + `os.replace`) prêt pour `project.data_volume`. |
| Worker / superviseur | service dédié | `app/domain/worker_cycle.py` : le conteneur worker du châssis appelle `run_cycle`, qui sert la file `wf_tasks` (SKIP LOCKED, bail + fence) jusqu'au SIGTERM. Pas de broker. |
| Blender | runner sur le serveur | runner distant sur le PC de l'utilisateur, claim/lease en HTTPS sortant (M5, non implémenté). Rien ajouté à l'image du VPS (1 Go RAM). |
| Proxy / SSE | Nginx | Traefik du châssis, intouché. SSE servi par FastAPI (`/api/wf/v1/.../events`), keepalive 15 s, reprise `Last-Event-ID`. |
| Auth / tenants | auth propre | JWT Bearer du châssis ; un tenant personnel par utilisateur (`wf_tenants.personal_user_id`) ; ACL tenant sur monde, révision, blob et flux. |
| Exposition | — | Studio derrière connexion, rôle minimal `WF_MIN_ROLE=admin` pendant le développement (le déploiement est public dès le push). |
| Routes | — | API `/api/wf/v1` via `app/domain/routers.py` ; front `/studio`, `/studio/:worldId` via `frontend/src/domain/routes.tsx`. Tables préfixées `wf_`, migration dans la chaîne `alembic/domain`. |
| Tests navigateur | Playwright dans l'app | paquet séparé `e2e/` (le `package.json` du front reste celui du châssis). |
| Budget | LOCAL_ONLY, 0 | identique ; aucun appel IA à M1, coûts affichés à 0 car aucun appel n'existe. Futurs appels via le llm-proxy partagé. |
| Déploiement | contrôlé | push direct sur `main` autorisé par l'utilisateur. |

## Conséquences
- Les requêtes spatiales lourdes (intersection d'emprises, index R-tree) devront être faites en Python ou réévaluées si M6 le mesure nécessaire.
- Un blob en bytea pèse sur la base partagée : quota `WF_MAX_BLOB_BYTES` (20 Mo) et passage à `fs` dès que le volume existe.
- Le worker du châssis n'a qu'1 Go : seuls des générateurs CPU légers y tournent ; tout ce qui est lourd ira au runner distant.
