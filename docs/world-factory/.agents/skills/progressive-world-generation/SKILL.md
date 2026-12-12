---
name: progressive-world-generation
description: "Organiser les tâches pour montrer des étapes 3D réelles avant le résultat final."
---

# Progressive World Generation

## Activation et mission
Organiser les tâches pour montrer des étapes 3D réelles avant le résultat final. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
brief, DAG, bibliothèque, budget, capabilités. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
plan milestone, previews, commits, stable jouable. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Prioriser plan/terrain/greybox puis premier parcours stable.
2. Décomposer bâtiment en composants indépendants et produire candidate au fur et à mesure.
3. Publier uniquement preview structurellement valide et blobs disponibles.
4. Émettre tâches et corrections par ID/AABB, conserver preuve réelle.
5. DAG par dépendances, poids acceptés, interruptions et limites.
6. Promouvoir stable seulement aux gates.

## Critères d’acceptation et tests
Au moins trois changements réels distincts, même monde, aucune vidéo ou progrès factice, reprise. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Si tâche longue afficher heartbeat et checkpoint ; garder dernier monde stable. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Voir apparaître routes, volumes, façades et volets.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/05-production-runtime.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [orchestration](../orchestration/SKILL.md), [progress-reporting](../progress-reporting/SKILL.md), [scene-assembly](../scene-assembly/SKILL.md).
