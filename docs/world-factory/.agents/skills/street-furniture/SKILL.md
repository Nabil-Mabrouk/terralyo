---
name: street-furniture
description: "Peupler rues et places d'objets utiles avec logique fonctionnelle, distribution et interactions."
---

# Mobilier urbain et accessoires

## Activation et mission
Peupler rues et places d'objets utiles avec logique fonctionnelle, distribution et interactions.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
plan, zone d'usage, catalogue, densité, circulation, budget et époque.

## Livrables attendus
instances et placements, règles, collisions/interactions, candidats nouveaux.

## Procédure opérationnelle
1. Définir besoins par fonction : lampadaires le long des axes, bancs orientés vues, poubelles près des usages, barrières aux limites, tables sur terrasse. Chercher catalogue.
2. Placer selon sockets/sol, distances, alignements et dégagements ; éviter portes, rampes, nav et routes. Varier état/couleur/rotation seulement si plausible.
3. Distinguer statique, interactif, dynamique ; collider et comportement nécessaires uniquement. Assigner groupes d'instancing et LOD ; objets importants IDs uniques.
4. Ajouter détails narratifs localisés et cohérents (panneaux, vélo, pot, journaux), vérifier époque/langue/licence des graphismes. Éviter densité de clutter aléatoire.
5. Tester vue piétonne, circulation, collisions, pickup et performance ; changement d'un objet invalide seulement zone et tests concernés.

## Critères d’acceptation et tests
Objets reposent au sol, pas de blocage, diversité sans incohérence, interactions et identité préservées.

## Échecs et stratégies de récupération
Banc dans mur → collision placement ; enseignes texte illisible → créer vectoriel/licence ; trop de draw calls → instancing.

## Exemple de mission
Terrasse 4 tables, chaises alignées, passage libre entre porte et trottoir.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

