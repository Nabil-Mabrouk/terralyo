---
name: automated-playtesting
description: "Tester parcours, input, interactions, collisions, états et stabilité via harness déterministe et session graphique."
---

# Playtesting automatisé

## Activation et mission
Tester parcours, input, interactions, collisions, états et stabilité via harness déterministe et session graphique.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
build staging, exigences, test scene, input map, world IDs et parcours.

## Livrables attendus
suite tests, logs, traces, captures et verdict par exigence.

## Procédure opérationnelle
1. Définir cas arrange-act-assert avec seed, révision, préconditions, spawn, actions et timeouts ; test déterministe séparé du gameplay aléatoire. Utiliser moteur headless pour logique, graphique pour rendu.
2. Exposer interface test contrôlée (move, look, interact, read_state, screenshot), ne pas contourner collision par teleport dans test de navigation. Simuler input actions, vérifier état et position.
3. Tester parcours spawn→place→intérieur→sortie, portes, pickup, murs, escaliers, limites, pause, manette débranchée (si support test), save/load. Répéter actions et états adverses.
4. Capturer trace reproductible, erreurs, événements et captures aux points clés ; distinguer bug test, bug jeu et indisponibilité outil. Tester manette physique manuellement en complément.
5. Après patch, exécuter tests locaux et smoke global, comparer résultats baseline, réparer borné. Build terminal exige gates obligatoires ; non testé explicite.

## Critères d’acceptation et tests
Tous tests obligatoires pass avec preuves, aucune crash/script error sur parcours, tests negatifs, contrôle physique not_run si absent.

## Échecs et stratégies de récupération
Test flaky → fixer timing/seed ; agent se téléporte → invalider preuve ; outil non dispo → partial et commande reproduction.

## Exemple de mission
Appuyer A devant café fermé, vérifier state door.open=true, marcher au travers, sortir et recharger save.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [quality](../../../contracts/quality.md)
- [production](../../../contracts/production.md)

Compétences connexes : [player-controller](../player-controller/SKILL.md), [object-interaction](../object-interaction/SKILL.md), [quality-gates](../quality-gates/SKILL.md), [regression-testing](../regression-testing/SKILL.md).

