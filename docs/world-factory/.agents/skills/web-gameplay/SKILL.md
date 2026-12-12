---
name: web-gameplay
description: "Rendre une révision stable jouable via Rapier, souris, clavier et manette."
---

# Web Gameplay

## Activation et mission
Rendre une révision stable jouable via Rapier, souris, clavier et manette. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
stable snapshot, colliders, interactions, mapping. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
player controller, physics, audio, input tests. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Créer capsule kinematic et fixed-step physique, gravité et safe spawn.
2. Définir layers et collision simplifiée, raycast interaction ID.
3. Poll gamepad axes/buttons par frame, deadzone et remapping, pointer lock par geste.
4. Implémenter porte hinge et feedback, pickup simple, Web Audio spatial.
5. Isoler stable snapshot des patches preview, migrer à pause.
6. Tester contrôles, collision, limites, audio/mute, perf et matériel.

## Critères d’acceptation et tests
Parcours spawn-place-café, collision mur, interaction réelle, aucune hot swap dangereuse. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Si Gamepad absent clavier fallback, noter test physique non fait ; si spawn invalide garder ancienne stable. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Explorer café à la manette pendant build suivant.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/01-product-spec.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [player-controller](../player-controller/SKILL.md), [physics](../physics/SKILL.md), [object-interaction](../object-interaction/SKILL.md), [environmental-audio](../environmental-audio/SKILL.md).
