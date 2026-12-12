# ADR-terralyo-0003 — Superviseur, DAG, worker CPU, ledger et passerelle modèle (M3, accepté, 2026-12-12)

## Contexte
La gate M3 (docs/09-roadmap-acceptance.md) exige :
- les battements d'un worker silencieux et un résumé au plus toutes les 120 s ;
- l'annulation et la reprise d'un run, ainsi que la reprise après crash ;
- des appels concurrents sous budget 0 ou sous un plafond donné ;
- la gestion d'un timeout fournisseur.

Les tests d'acceptation concernés sont AT-05, AT-08 et AT-11. La file Postgres de M1 (bail, fencing, pause/annulation) existait déjà. En revanche, le superviseur ne tournait qu'entre deux tâches : il ne pouvait donc pas voir une tâche longue devenir muette. Aucune clé fournisseur n'existe et le budget reste à 0. Le seul fournisseur « payant » est donc synthétique, réservé aux tests.

## Décisions
1. **Run = DAG explicite** (migration `0003_wf`).
   - Chaque étape a une clé, un handler, un poids et des dépendances. S'y ajoutent une capacité (`cpu` aujourd'hui, `blender`/`gpu` plus tard) et un timeout.
   - Le plan est validé : clés uniques, dépendances connues, aucun cycle. Il est ordonné topologiquement. L'ancienne forme linéaire reste acceptée.
   - Une tâche n'est réclamable que si toutes ses dépendances ont réussi.
   - Un échec définitif marque ses dépendants transitifs `skipped` (événement `task.cancelled`, raison `dependency_failed`). Le run se termine donc au lieu de rester bloqué indéfiniment, ce qui était un défaut latent de M1.
2. **Superviseur indépendant de l'exécution.**
   - `serve()` lance une boucle de supervision (1 s) à côté de N exécuteurs (`WF_WORKER_CONCURRENCY`, 2 par défaut).
   - Chaque exécuteur fait tourner son handler à côté d'une boucle de contrôle (`control_poll_seconds`). Cette boucle :
     - renouvelle le bail ;
     - tue la tâche si le run est annulé (`task.cancelled`) ;
     - applique le timeout de la tâche (échec réessayable) ;
     - abandonne le résultat si le bail est perdu.
   - L'arrêt du worker rend aussitôt ses tâches à la file.
3. **Liveness honnête.**
   - Un handler signale une progression réelle (`report_progress`, événements `task.progress` coalescés) et des points de reprise (`save_checkpoint`, `checkpoint.saved`, avec fencing).
   - Pour une tâche en vol, le superviseur distingue trois états :
     - `active` : signal récent ;
     - `silent` : bail vivant mais aucun signal depuis `silence_seconds` (90 s) ;
     - `lost` : bail expiré, donc reprise.
   - `run.heartbeat` est émis toutes les 30 s avec cet état par tâche. `run.summary` est émis toutes les 120 s : c'est un texte construit par gabarit à partir des métriques (jamais par un modèle) et du ledger.
   - La progression reste pondérée par tâches acceptées. Jamais au temps écoulé.
4. **Run `blocked` = attente de décision** (il ne figure plus dans `TERMINAL_RUN`).
   - Une tâche qui lève `TaskBlocked` (budget refusé, usage inconnu, timeout fournisseur) met le run en `blocked`. Le verrou de branche est conservé.
   - `resume` remet les tâches bloquées en file, qui réévaluent la politique. `cancel` termine le run et libère la branche.
   - Il n'y a aucune nouvelle tentative automatique.
5. **Worker CPU = processus `spawn` tuable.** Le calcul long tourne hors de la boucle asynchrone : bail, annulation et supervision restent réactifs. Le processus est tué à l'annulation et au timeout. Les workers s'enregistrent (`wf_workers` : identité, capacités, versions, dernier signal ; `GET /workers`).
6. **Ledger Decimal multi-scope.**
   - Tables `wf_budget_scopes`, `wf_model_calls` et `wf_budget_charges`. Les montants sont en NUMERIC(20,10) sur PostgreSQL ; SQLite stocke une chaîne décimale exacte (type `Money`).
   - Disponible = plafond − coût reconnu − réservations ouvertes (`reserved` + `unknown`).
   - La réservation verrouille toutes les scopes en jeu (tenant, run) dans l'ordre des identifiants, puis l'appel a lieu hors transaction. Deux appels concurrents ne peuvent donc pas dépenser le même solde (testé sur PostgreSQL).
   - Un timeout, un usage absent ou une catégorie facturable non mappée donnent `unknown` : la réservation est maintenue et la tâche bloquée.
   - `POST /runs/{id}/costs/reconcile` (owner uniquement) clôt une ligne avec le montant facturé.
   - Un dépassement est enregistré en totalité et bloque les scopes concernées.
   - Alertes à 50, 80 et 95 % (`budget.warning`).
7. **Passerelle modèle, fail closed.**
   - Elle est le seul chemin vers un modèle. Sous LOCAL_ONLY, un fournisseur non local n'est jamais appelé (`budget.blocked`, `provider_called: false`).
   - Un appel externe est refusé dans plusieurs cas : fournisseur absent, tarif absent, tarif synthétique hors test, devise différente, ou borne haute non calculable.
   - Clé d'idempotence = tâche + étape. Un retry rejoue la réponse d'un appel `settled` : le fournisseur n'est pas rappelé.
   - Un appel resté `reserved` (worker mort pendant l'appel) passe `unknown` et exige un rapprochement. Après rapprochement, une nouvelle tentative est une nouvelle dépense potentielle (`retry_of`, clé `#n`).
   - Fournisseurs actuels :
     - `local-rules/intent-fr@1`, l'interpréteur M2, coût API nul, une ligne de ledger « local » ;
     - `mock-paid/synthetic-test`, synthétique, scénarisé (ok/slow/timeout/no_usage/overrun/unmapped/error_*), enregistré seulement si `WF_MOCK_PROVIDERS=true` et hors production.
8. **Runs de diagnostic** (`POST …/diagnostics`, `WF_DIAGNOSTICS=true`, désactivé par défaut).
   - Ils font un vrai travail : SHA-256 itéré, déterministe et reprenable depuis le checkpoint.
   - Le DAG relie deux branches CPU parallèles (l'une peut être silencieuse) à une étape passerelle. Aucune révision n'est commitée.
   - Ils servent aux vérifications d'exploitation et à l'E2E.

## Conséquences
- `GET /runs/{id}/costs` renvoie le ledger réel : calculé, réservé, facturé, inconnu, scopes, ventilation par tâche et par modèle. Le studio affiche liveness, résumé, blocage et budget à partir de ces données réelles.
- Le châssis a `autoflush=False`. `lock_branch` flushe donc avant de relire la branche : sans cela, deux événements d'une même transaction pouvaient recevoir la même séquence (défaut vu au crash réel avec deux tâches parallèles).
- Les cadences sont des bornes supérieures. Battement et résumé partent avec une petite avance (au plus 5 % de la cadence, ou deux périodes de la boucle plus 0,5 s). Seuls les battements réarment l'horloge des battements.
- SQLite (dev et tests) ignore `FOR UPDATE`. `lock_branch` y prend donc le verrou d'écriture par une écriture neutre, sinon superviseur et exécuteurs concurrents pouvaient réutiliser une séquence d'événement. PostgreSQL garde le verrou de ligne.
- Correctif M0 découvert sur base vierge : deux premières requêtes simultanées d'un utilisateur créaient deux tenants personnels. La seconde échouait en 500, avec `MissingGreenlet` après le rollback. La correction utilise un savepoint et relit le tenant.
- **Reporté** :
  - protocole worker distant HTTP (`/workers/claim`, identifiants dédiés), nécessaire au worker Blender sur le PC de l'utilisateur : M5 ;
  - adaptateurs fournisseurs réels (via le `llm-proxy` de la flotte, cf. `AGENTS.md`), tarifs officiels datés et rapprochement de factures exportées : M7, avec autorisation explicite ;
  - levée d'un blocage pour dépassement : aucune commande dédiée pour l'instant, décision humaine en base.
