# Données, API et protocole temps réel

## Modèle relationnel cible
Toutes tables privées portent tenant_id ; FK composites tenant_id + id ou contraintes équivalentes. Utiliser migrations Alembic et transaction. Identifiants UUID ou slug validé, timestamps UTC, Decimal/NUMERIC pour argent. Ne pas utiliser float pour ledger.

| Table | Champs/index/contraintes essentiels |
|---|---|
| tenants, users, memberships | rôle owner/editor/viewer/admin, unique tenant/user ; password hash Argon2id si local ; sessions expirables |
| worlds | tenant, name, input mode, brief, AOI, seed, schema_version, created_at, soft_deleted_at |
| branches | world_id, work_head, stable_head, next_event_seq, active_mutation_run, version CAS |
| revisions | branch_id, id, parent_id, ordinal, manifest_hash, patch_hash, author/run, preview/validated/rejected, gates, created_at ; immutable |
| entities / revision_entities | revision, entity_id, parent, asset_ref, chunk, local transform, component metadata ; snapshot materialization ou copy-on-write ; index chunk/id |
| assets / asset_versions | owner/visibility, logical ID, immutable version, manifest hash, status/license, semantic tags, unique owner/id/version |
| blobs / blob_refs | sha256, size, MIME, storage key, ACL indirecte via references, état quarantaine et rétention ; aucune ACL par hash seul |
| runs / tasks / task_attempts | status, plan_version, inputs hash, dependencies, worker, lease/fence, timeout, checkpoint, result, error, accepted_weight |
| events | branch_id, seq unique, run_id nullable, type, schema version, payload, occurred_at ; index branch/seq |
| model_rates / budget_scopes / reservations / usage | provider, model ID, effective date, currency, rate buckets, upper bound, cost computed, billed, unknown, request_id unique, scopes |
| geo_sources / acquisitions / provenance | dataset version, hash, license, CRS, source feature, field classification, timestamp |
| quality_issues / evidence | entity/component, revision, severity, screenshots, camera, metric, status, linked patch, tests |
| workers | identity, capabilities, versions, max concurrent, last heartbeat, credential rotation |
| idempotency / audit | tenant, actor, method+route+key, request hash, response, expiry ; security audit append-only |

## API cible (préfixe /api/v1)
OpenAPI de départ dans `contracts/web/openapi.yaml` ; ajuster via ADR et tests contractuels. Toutes routes auth sauf health et login. Les réponses d'erreur ont `{code,message,details,request_id}` sans secret. IDs résolus avec tenant/role côté serveur. POST avec Idempotency-Key ; même clé + corps différent -> 409. GET pagination cursor. Pas de données personnelles dans logs ou prompts non nécessaires.

- POST /worlds : mode prompt/address/transform, prompt/adresse résolue, rayon, budget, qualité ; crée world/branch/run, 202 + IDs et urls. GET /worlds et /worlds/{id}. POST /geocode : suggestions explicites source/precision ; aucun achat ni appel payant.
- GET /worlds/{id}/branches/{branch}/snapshot?revision=... : snapshot cohérent + seq watermark live, stable head, entités, refs et environnement. GET .../events?after=... : SSE (voir protocole). GET .../revisions : timeline paginée. POST .../fork : base explicite ; POST .../edits : sélection + base + prompt + scope + budget ; 202.
- GET /runs/{run_id}, POST /runs/{run_id}/commands : pause/resume/cancel ; pause coopérative et checkpoints ; si terminal, resume crée run enfant via service explicite. GET /runs/{id}/costs : ledger calculé/réservé/facturé/inconnu.
- GET /assets : filtres category/tags/size/style/license/status, GET /assets/{id}/versions/{version} ; GET /blobs/{sha256} : accès via refs autorisées, MIME allowlist et range si utile ; cache immutable seulement public vérifié, privé Cache-Control private/no-store selon contenu. Pas de directory listing.
- POST /workers/claim, /workers/tasks/{id}/heartbeat, /workers/tasks/{id}/result : credentials dédiés, lease/fence, validation de schema, uploads staging avec limites et hash. API worker inaccessible aux utilisateurs ordinaires. Pas de connexion directe à PostgreSQL depuis worker distant.

## Conventions de snapshot
`schema_version: 1`, `world_id`, `branch_id`, `revision_id`, `stable_revision_id`, `event_watermark`, `entities` indexables par ID, `environment`, `assets` refs pinning (asset_ref→hash et media), `playable`, `provenance`. Le snapshot live et son watermark sont lus dans la même transaction cohérente. Un snapshot historique porte la séquence de lecture actuelle mais le client historique n'applique pas les deltas live. Reconnexion : GET snapshot live puis SSE after=watermark ; pas de trou entre snapshot et abonnement. Un snapshot ne contient jamais tokens API ni paths filesystem.

## Événement canonique
`schema_version`, `event_id`, `world_id`, `branch_id`, `sequence` entier contigu par branche, `occurred_at`, `type`, `run_id`, `task_id`, `payload`. Type namespaced pointés V2 ; mapper les noms V1 underscore dans adaptateur unique, sans double journal. Tous les événements durables partagent la séquence même si filtrage UI ; le client consomme également les événements non visuels. Une preview de worker non commitée est une preuve, pas un changement canonique. `revision.committed` contient `base_revision`, `revision_id`, `stable_revision_id`, `operations` (liste atomique), `reason`, `playable` et summary impact. Les upsert d'entités sont complets pour simplifier le reducer ; supprimer explicitement ; matériaux/audio/env peuvent être opérations set_environment ou entity.upsert. Aucune URL arbitraire fournie par modèle. L'événement `revision.stable` promeut le work_head courant jouable après gates, sans modifier work_head ; `revision.committed` conserve le stable head précédent. Pour promouvoir une ancienne meilleure révision, produire un nouveau commit avec son contenu puis la valider. Les événements task/quality/budget ne modifient pas la scène. Un event contenant uniquement metadata ne déclenche pas de rebuild visuel.

### Transport SSE
`id: <sequence>`, `event: world`, `data: <JSON envelope>` ; `\n\n` ; Content-Type text/event-stream, Cache-Control no-cache, X-Accel-Buffering no, keepalive commentaire indépendant 15 s. Le serveur lit events > cursor triés, s'abonne au signal puis repoll durablement ; ne pas se fier uniquement à pub/sub. Last-Event-ID (navigateur) prioritaire si présent, after query pour première connexion. Cursor trop ancien/rétention, gap ou base incorrecte -> event control resync_required (sans id durable), fermer, client snapshot. Après 401/403 stopper et demander auth. Backoff borné avec jitter, session expirée et ACL revalidées. SSE déconnecté n'arrête pas run. Aucun coût IA pour keepalive. Les events ne contiennent que metadata ; pas de GLB base64.

### Client reducer et rendu
Ignore duplicate seq <= cursor ; seq > cursor+1 -> resync ; vérifier world/branch ; pour revision.committed, base == current work_revision et parent/asset/transform valides, appliquer opérations sur copie, valider graph, commit store atomiquement. Cursor avance uniquement après validation de l'événement ; distinguer store canonique de rendered_revision (async GPU loading). En cas d'échec blob, conserver dernier mesh visible, retries bornés, afficher erreur, reload snapshot si nécessaire. Pour stable mode, charger snapshot stable et ignorer work updates pour physique ; notification nouvelle stable. Pour replay, mémoriser head live hors viewport, pas d'application au snapshot historique. Contrats JSON et fixtures dans `contracts/web/`, `examples/web/`, reducer Python de référence dans tools/web_protocol.py.
