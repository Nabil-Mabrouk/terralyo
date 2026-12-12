# Architecture technique cible — décision V2

## Architecture logique
```
Browser React + TS + R3F/Three + Rapier + Web Audio
   | HTTPS (REST + SSE) / GLB, KTX2, audio, previews
Nginx (TLS, limites, routage)
   | FastAPI (auth, ACL, orchestration commandes, snapshot, flux)
   | PostgreSQL + PostGIS (canonique, révisions, jobs, outbox, budget)
   | Valkey + Celery (notification et livraison de tâches, non canonique)
   | CAS local (blobs immuables, uploads staging, accès autorisé)
   + supervisor (DAG, liveness, budget, publication, recovery)
   + workers CPU (GIS, Blender headless, compaction, QA déterministe)
   + workers locaux optionnels (GPU, LLM local, vision navigateur)
   + passerelle modèles (local et API autorisées uniquement)
```
MVP monolithe modulaire Python, pas de microservices distribués prématurés. Processus API/superviseur/worker séparés ; PostgreSQL autorité unique ; Celery/Valkey peut être ajouté au jalon de parallélisme. MVP peut utiliser une queue PostgreSQL avec SELECT FOR UPDATE SKIP LOCKED + leases et polling ; ne pas maintenir deux systèmes de vérité. Les workers sont des processus sans privilèges, outils versionnés, ressources limitées. Le code métier reste indépendant de Celery. Déploiement mono-VPS Docker Compose, développement local. Nginx sert frontend statique et proxy API. WebGL2 baseline validée, WebGPU option après tests de rendu, ne pas supposer équivalence automatique des shaders. Godot est export facultatif ; les scènes Godot et Blender ne sont pas la source de vérité.

## Modules et interfaces
`auth`: utilisateurs, sessions cookie HttpOnly/Secure/SameSite, CSRF écriture, rôles. `worlds`: world, branche, versions, entités, composants, géoref. `revisions`: planning de patch, préconditions, apply atomique, snapshots, diff, undo, fork. `catalog`: recherche, manifest, CAS, ACL, licences, pinning. `runs`: state machine, DAG, tâches, leases, checkpoints, cancellation. `events`: outbox durable, séquence par branche, SSE et replay. `models`: router, provider adapters, normalized usage, budget transactionnel, audit. `geo`: sources autorisées, cache AOI, provenance, projection, import. `production`: générateurs déterministes, Blender runner, validation, outputs staging. `quality`: tests, critique visuelle, comparaison, preuve. `observability`: metrics/logs/health, dashboard de production. `workers`: capabilities, claim, heartbeats, upload autorisé. Interfaces pures pour tests ; les routes n'écrivent pas directement dans les blobs ou tables de budget.

## Arborescence à implémenter par l'agent
```
apps/web/src/{app,features/{studio,viewer,timeline,agents,play,assets,budget},runtime,api,components}
apps/api/src/worldfactory/{auth,worlds,revisions,catalog,runs,events,models,geo,quality,workers}
apps/supervisor/
apps/worker/
packages/protocol/        # JSON Schema canonique et types TS générés
packages/generators/      # paramètres validés, Blender scripts approuvés
packages/skills-runtime/  # catalogue, manifest, invocation et traces
infra/{compose,nginx,migrations,monitoring}
tests/{unit,integration,e2e,fixtures,benchmarks}
```
Ne pas créer une forêt de services vides : chaque jalon introduit uniquement ce qu'il teste. Le dossier fourni inclut des contrats et primitives de référence, non ces apps terminées.

## Choix de données
PostgreSQL transactions pour revisions et ledger ; PostGIS géométries source SRID connu, conversions explicites. UUID pour monde/branche/run/tâche, IDs stables pour entités. Rendu Y-up +X est, -Z nord ; WGS84 pour géocodage (longitude, latitude), projection métrique adaptée (France métropole EPSG:2154 ; vérifier zone), origine locale conservée, altitude référence définie ; conversion unique Blender Z-up via glTF. Renderer reçoit seulement transforms locales, pas coordonnées longitude/latitude directement. Quaternions à l'exécution, degrés Euler ordre XYZ fixé dans manifest V1 et converti une fois ; matrice parent/enfant documentée. Vérifier cube 1 m et axe nord.

## Modèle de cohérence
Le monde canonique est une révision immutable avec manifest d'entités et références exactes. Deux pointeurs par branche : work_head (prévisualisation) et stable_head (jouable validé). Un run détient le verrou de mutation logique de sa branche ; les workers peuvent produire des candidats disjoints en parallèle, un commit coordinator sérialise les patches via compare-and-swap. Une révision de staging preview peut être publiée en work_head seulement si intégrité structurelle et droits de lecture validés, même si critique visuelle non passée. stable_head avance uniquement après gates. Retour arrière = nouveau commit pointant vers contenu précédent, jamais décrément de séquence ni modification du passé. Les branches ont leur propre séquence d'événements. Les blobs publiés avant commit sont immuables, mais non accessibles à un utilisateur avant autorisation de la référence. Commit révision + event/outbox dans la même transaction ; en cas crash, blob orphelin GC différé, pas de révision pointant vers contenu absent. Journal durable ordonné ; SSE est un mécanisme de distribution, pas une base.

## Interface frontend
React pour UI et état sélection/run ; store normalisé d'entités (id→record), runtime Three/R3F séparé du rendu React, aucun setState par frame pour coordonnées joueur. Asset loader GLTFLoader + compression seulement après compatibilité (Meshopt/Draco, KTX2/Basis). Pool de resources avec comptage de références, disposal contrôlé, requêtes annulables, cache immuable par hash. Préparer remplacements async, swap atomique à frontière frame lorsque toutes ressources nécessaires sont disponibles ; conserver ancien objet si chargement échoue, signaler revision rendered vs committed. Physique Rapier isolée, pas de rebuild hors delta. Timeline déconnecte du flux de mutation visuelle tout en mémorisant head live. Web Audio spatial, autoplay via action utilisateur. Rendu instancié pour objets répétés sans perte d'ID de sélection ; conversion en instance indépendante lorsque personnalisée. Dégradations explicites sur mobile/faible GPU.

## Backend
REST pour commandes et snapshots, SSE same-origin pour événements durables (Last-Event-ID), téléchargement via endpoint autorisé / assets hash. POST Idempotency-Key pour mutations ; If-Match/base_revision pour patches ; 409 conflit, 422 validation, 429 quota, 402 code métier budget seulement si pertinent, 503 worker indisponible. Auth à chaque appel, y compris SSE et blobs. Worker pulls via HTTPS mTLS ou jeton rotatif scope tâche ; uploads signés à durée limitée ou API streaming vérifiée. Aucune connexion DB publique. Uploads et downloads bornés. Définir délais, retry/backoff, requests idempotentes.

## Concurrence et reprise
Claim tâche atomique, lease avec fencing token monotonique ; seul lease courant peut soumettre résultat, le commit vérifie base/inputs/checkpoint. Workers peuvent exécuter au moins une fois ; publication idempotente et content-addressed. Si heartbeat expiré, relancer seulement les opérations idempotentes et appels IA dont la facturation/état sont résolus. Arrêt contrôlé et réconciliation des réservations incertaines. Outbox poller ou LISTEN/NOTIFY comme signal, jamais source unique. Superviseur récupère les jobs orphelins après redémarrage. Pas de verrou DB pendant appel modèle ou processus Blender.

## IA et sécurité
Séparer agents de développement (Codex/Claude Code qui construisent l'application) et agents runtime (modèles pilotés via API/LLM local). L'application n'exécute pas la CLI de Codex/Claude Code par défaut et ne dépend pas d'abonnement interactif. Provider adapter vérifie capacité structurée, vision, contexte et métriques tarifaires réelles. Toute sortie modèle est donnée non fiable, validée par JSON Schema et politique. Pas de tool libre shell ou accès réseau arbitrary : liste d'outils argumentés, sources allowlist, sandbox, outputs non exécutables. Coûts développement externes distincts des coûts runtime ; si CLI ne fournit pas usage complet, consigner inconnu et ne pas annoncer un montant exact.
