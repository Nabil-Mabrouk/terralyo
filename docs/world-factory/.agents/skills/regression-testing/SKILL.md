---
name: regression-testing
description: "Garantir qu'une modification préserve zones, contrats, comportements, états et performances non concernés."
---

# Tests de non-régression

## Activation et mission
Garantir qu'une modification préserve zones, contrats, comportements, états et performances non concernés.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
baseline revision, patch impact, tests historiques, captures et profils.

## Livrables attendus
diff de hashes, résultats local/voisin/global, défauts et verdict.

## Procédure opérationnelle
1. Sélectionner tests selon impact et dépendances, inclure invariants (IDs, versions, non-impact hashes, licences, save schema). Baseline vérifiée avant comparaison.
2. Exécuter tests unitaires assets/générateurs, intégration scène affectée, parcours voisins et smoke global ; vérifier réutilisation et cache. Tests graphiques sur GPU, headless logique seulement.
3. Comparer captures à caméra fixe et métriques performance avec tolérances documentées ; tenir compte nondéterminisme moteur, ne pas exiger hash image identique sans contrôle.
4. Pour défaut nouveau, bloquer commit, isoler cause, réparer dans limite ; ajouter fixture minimale. Si baseline déjà échoue, distinguer défaut préexistant, ne pas le masquer.
5. Pour migration multi-jeux, exécuter suite de chaque jeu consommateur ; garder ancienne version. Consigner preuves et test not_run si outil indisponible.

## Critères d’acceptation et tests
Aucun nouveau défaut bloquant, non-impact hashes identiques ou différence justifiée, tests impact pass et smoke pass, rapport reproductible.

## Échecs et stratégies de récupération
Flaky → stabiliser/rejouer contrôlé ; comparaison hardware différent → invalid baseline ; patch touche non-impact → replan.

## Exemple de mission
Changer musique : vérifier audio + lancement, hashes meshes/nav et builds autres jeux inchangés.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

