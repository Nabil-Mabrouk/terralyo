---
name: distributed-workers
description: "Planifier et reprendre des tâches CPU/GPU/locales avec leases, fencing et checkpoints."
---

# Distributed Workers

## Activation et mission
Planifier et reprendre des tâches CPU/GPU/locales avec leases, fencing et checkpoints. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
DAG, worker capabilities, inputs, limits, budgets. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
claim API, heartbeat, results, retry, lease recovery. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Enregistrer worker identité/capabilités versions et limite ressources.
2. Claim atomique tâche compatible avec lease/fence, lock court.
3. Télécharger inputs autorisés et vérifier hash, sandbox non-root, sortie staging.
4. Heartbeat et checkpoint, cancel coopératif et timeout.
5. Valider result seulement lease courant, publication idempotente et coûts reconciled.
6. Worker local sortant HTTPS, offline explicite, fallback CPU uniquement validé.

## Critères d’acceptation et tests
Crash/retry sans double commit, stale result rejeté, aucune clé globale worker. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
GPU hors ligne bloque task GPU sans arrêter CPU, appels facturés inconnus non retry. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
PC local prend QA vision, Contabo génère GLB CPU.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/05-production-runtime.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [orchestration](../orchestration/SKILL.md), [progress-reporting](../progress-reporting/SKILL.md), [security-sandbox](../security-sandbox/SKILL.md).
