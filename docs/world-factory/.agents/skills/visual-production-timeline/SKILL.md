---
name: visual-production-timeline
description: "Construire un historique visuel rejouable des révisions, comparaisons et variantes."
---

# Visual Production Timeline

## Activation et mission
Construire un historique visuel rejouable des révisions, comparaisons et variantes. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
revisions, snapshots, deltas, previews, timestamps. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
timeline, replay controller, comparison, fork UI. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Indexer révision et preuves, afficher preview/stable/rejected et coût.
2. Scrub charge snapshot ciblé et deltas, pas flux live en mode historique.
3. Comparer mêmes IDs et caméra/éclairage contrôlés.
4. Revenir live en chargeant watermark, nombre updates en arrière-plan.
5. Fork ancien head via API, réutiliser blobs.
6. Appliquer politique de rétention avec références protégées.

## Critères d’acceptation et tests
Replay exact, retour live sans trou, before/after réel, état historique immutable. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Blob ancien manquant : afficher indisponible, jamais substituer latest. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Comparer façade v1 et v3 puis fork nocturne.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/03-visual-experience.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [asset-versioning](../asset-versioning/SKILL.md), [event-streaming](../event-streaming/SKILL.md), [scene-delta-protocol](../scene-delta-protocol/SKILL.md).
