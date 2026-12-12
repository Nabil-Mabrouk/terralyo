---
name: event-streaming
description: "Diffuser journal durable et continu par SSE avec reconnexion, replay et contrôle d’accès."
---

# Event Streaming

## Activation et mission
Diffuser journal durable et continu par SSE avec reconnexion, replay et contrôle d’accès. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
branch, event schema, auth, cursor. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
outbox transactionnel, endpoint SSE, tests. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Allouer seq contiguë par branche sous transaction commit, persister event.
2. Lire snapshot et watermark cohérents.
3. Stream after cursor avec polling durable + signal, keepalive 15s, no proxy buffering.
4. Vérifier ACL et session au connect et périodiquement.
5. Reconnect Last-Event-ID, duplicate/gap/resync.
6. traiter cursor expiré.
7. Garder non-visuels dans séquence et coalescer UI, pas journal.

## Critères d’acceptation et tests
Crash commit/event atomique, no gap/loss, tenant isolation, reconnexion E2E. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Rétention ou seq invalide -> resync_required et snapshot ; 403 stop. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Fermer onglet, produire 10 deltas et revenir.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/06-data-and-api.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [scene-delta-protocol](../scene-delta-protocol/SKILL.md), [progress-reporting](../progress-reporting/SKILL.md), [platform-observability](../platform-observability/SKILL.md).
