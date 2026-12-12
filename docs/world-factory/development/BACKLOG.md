# Backlog de développement — ordre de référence

Chaque issue doit avoir code, tests, preuves et état dans STATUS. Priorité P0 = nécessaire à la première tranche. Ne pas traiter des tickets futurs avant la gate précédente, sauf prérequis indispensable et ADR. Les spécifications et AT sont dans docs/09-roadmap-acceptance.md.

| ID | Jalon | Ticket / sortie attendue | Dépendances | Tests |
|---|---|---|---|---|
| D001 | M0 | Préflight OS/CPU/RAM/disque, versions et accès, définir repo | — | kit, profil |
| D002 | M0 | Init React TS/Vite, FastAPI, pytest, Playwright, lockfiles, scripts dev | D001 | build/lint/health |
| D003 | M0 | PostgreSQL dev, migrations tenant/world/branch/event, config zéro | D002 | migrations, mock budget |
| D004 | M0 | Générer/valider types wire JSON Schema et adaptateur V1 | D002 | schema fixtures |
| D005 | M1 | Viewport 3D WebGL2 calibration, store normalisé, caméra orbit | D002,D004 | cube 1 m screenshot |
| D006 | M1 | Générateur déterministe terrain/rue/5 bâtiments GLB ou meshes réels, source/manifest | D005 | seed, dimensions, hash |
| D007 | M1 | Commit CAS + snapshot + event durable par branche | D003,D004 | AT-03,08 |
| D008 | M1 | SSE + Last-Event-ID + snapshot/resync + Nginx dev | D007 | AT-04 |
| D009 | M1 | Runtime delta + loading/swap + asset pool | D005,D007,D008 | AT-03 |
| D010 | M1 | Lancer fixture create avec tâches réelles, affichage plan/volumes/matériaux | D006,D009 | AT-01 screenshots |
| D011 | M1 | Timeline minimal, retour live et état stable | D008,D009 | AT-04,15 |
| D012 | M2 | CAS blob store, hash/atomic/quarantine, ACL refs | D003 | AT-06,12 |
| D013 | M2 | Catalogue search lexical, manifests, versions, lockfile, candidates | D012 | AT-06 |
| D014 | M2 | Entity IDs et patch validator typed/spatial dependency graph | D007,D013 | AT-07,08 |
| D015 | M2 | Cache inputs/output hashes et selective rebuild, clone-on-write | D014 | AT-07 |
| D016 | M2 | Edit request/preview/rollback/fork + réutilisation second monde fixture | D015 | AT-06,07,08 |
| D017 | M3 | Run/task state machine, DAG, supervisor, checkpoints | D007,D014 | AT-05 |
| D018 | M3 | Worker CPU claim/lease/fence, timeout/cancel/resume | D017 | AT-05,08 |
| D019 | M3 | Heartbeat/résumé, progression pondérée, blocages et QA evidence | D017 | AT-05 |
| D020 | M3 | Ledger Postgres multi-scope Decimal, reserve/settle, unknown/reconcile | D003,D017 | AT-11 |
| D021 | M3 | Provider adapters mocks + local, rate card, fail closed, coût breakdown | D020 | AT-11 |
| D022 | M4 | Rapier capsule et colliders, navigation terrain et murs | D009,D014 | AT-09 |
| D023 | M4 | Pointer lock, clavier/manette, deadzone, remapping, pause | D022 | AT-09 |
| D024 | M4 | Porte/pickup/audio spatial, interaction IDs et feedback | D022,D023 | AT-09 |
| D025 | M4 | Stable gameplay head, update à pause, saves/migration | D024,D016 | AT-09 |
| D026 | M5 | Runner Blender approuvé, CLI headless, test GLB calibration | D018,D012 | AT-10 |
| D027 | M5 | Générateurs architecturaux paramétriques et mobilier, asset sources | D026,D013 | AT-06,10 |
| D028 | M5 | PBR/HDRI/textures et végétation, lighting et LOD | D027,D005 | AT-10,13 |
| D029 | M5 | QA screenshots, critique et correction locale, cache et budget | D028,D021 | AT-10,13 |
| D030 | M6 | Géocode adapter et choix candidat, AOI limitée | D017 | AT-02 |
| D031 | M6 | Ingestion fixture GIS, cache source, CRS, relief/routes/emprises | D030,D026 | AT-02 |
| D032 | M6 | Enrichissement réel et provenance/attribution, test source autorisée | D031,D027 | AT-02 |
| D033 | M7 | Registry skill manifests, handlers approuvés et validation schema | D017,D021 | disabled skill fail |
| D034 | M7 | Prompt→brief→DAG, structured model router, cache et scope | D033,D029 | AT-01,11 |
| D035 | M7 | Agent visual critic/rerun borné et patch, coût par asset | D034,D029 | AT-10,11 |
| D036 | M8 | UI studio complète et inspecteur, panneau agents/QA/coûts | D035,D011 | AT-15 |
| D037 | M8 | Follow Agent/caméra réalisateur, reduced motion | D036 | AT-15 |
| D038 | M8 | Timeline replay, comparaison, fork et Walk & Edit | D036,D016,D025 | AT-04,07,15 |
| D039 | M9 | Auth/session CSRF, tenant isolation toutes routes, permissions workers | D012,D018 | AT-12 |
| D040 | M9 | Compose prod, Nginx TLS, volumes, backup restore, quotas | D039 | AT-14 |
| D041 | M9 | VPS staging smoke, profiler, log retention, alerts | D040 | AT-13,14 |
| D042 | M10 | Second monde réel ou fictif, mesure réemploi + patch coût | D041,D035 | AT-06,07 |
| D043 | M10 | Export web offline si scope retenu, lockfiles licences et smoke | D042 | AT-16 |

Sécurité minimale (auth de développement privée, pas d'exposition publique, isolation DB et secrets) dès M0. D039 renforce et vérifie avant ouverture publique ; ne pas déployer une version pré-M9 sur internet. Budget gateway opérationnel avant tout appel payant, même en dev.
