---
name: cinematic-camera
description: "Mettre en scène les changements réels via une caméra automatique contrôlable."
---

# Cinematic Camera

## Activation et mission
Mettre en scène les changements réels via une caméra automatique contrôlable. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
events significatifs, bounds, viewport, préférences. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
queue highlights, transitions, modes camera. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Filtrer commits visibles et issues réelles, scorer importance/distance.
2. Grouper rafales, sélectionner AABB et caméra safe.
3. Interpoler avec limites et éviter clipping, fallback aerial.
4. Afficher raison factuelle, user input annule immédiatement.
5. Désactiver en play/reduced motion et gérer scene load pending.

## Critères d’acceptation et tests
User override, caméra non forcée en jeu, pas de faux changement, frame stable. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Bounds inconnue ou collision : rester vue actuelle et label. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
La caméra cadre la façade qui vient de changer.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/03-visual-experience.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [agent-visualization](../agent-visualization/SKILL.md), [web-rendering](../web-rendering/SKILL.md).
