---
name: environmental-storytelling
description: "Donner au monde des traces de vie crédibles par détails motivés, cohérence locale et narration non verbale."
---

# Histoire visuelle

## Activation et mission
Donner au monde des traces de vie crédibles par détails motivés, cohérence locale et narration non verbale.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
style bible, quartier, habitants fictifs, usages, époque, catalogue et parcours.

## Livrables attendus
micro-scénarios spatiaux, placements motivés, variantes et shots.

## Procédure opérationnelle
1. Définir histoire courte par lieu (activité, entretien, passé, occupation) et traduire en 3–5 indices visibles, plutôt qu'ajouter aléatoirement des objets.
2. Placer objets avec relations : tasse sur table, vélo près d'entrée, store sur commerce, traces d'usure où les gens passent. Respecter gravité, circulation et époque.
3. Construire contrastes entre lieux entretenus et patinés, hiérarchie visuelle, petits repères et points d'intérêt ; ne pas encombrer zones interactives.
4. Réutiliser kits narratifs paramétrables, préserver tags et IDs ; vérifier signe/langue, références et droits. Ne pas créer logos réels sans besoin ni permission.
5. Parcourir à vitesse joueur, vérifier lisibilité à distance, vues et intérêt ; supprimer détails redondants qui coûtent rendu sans renforcer récit.

## Critères d’acceptation et tests
Chaque détail notable a une raison spatiale, absence de clutter bloquant, cohérence avec climat/fonction, captures de parcours.

## Échecs et stratégies de récupération
Monde vide → ajouter activité ciblée ; bruit visuel → réduire répétition et saturation ; props flottants → placement/collision.

## Exemple de mission
Terrasse ouverte, menus près entrée, chaises partiellement occupées, livraison près porte de service.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [quality](../../../contracts/quality.md)
- [production](../../../contracts/production.md)

