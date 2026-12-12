---
name: physics
description: "Construire collisions efficaces, corps dynamiques et interactions stables avec unités, masses et couches cohérentes."
---

# Physique et collisions

## Activation et mission
Construire collisions efficaces, corps dynamiques et interactions stables avec unités, masses et couches cohérentes.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
mesh, catégories, usage, corps, moteur, fps physique, capsule, budgets.

## Livrables attendus
collision shapes, layers/masks, propriétés, tests et métriques.

## Procédure opérationnelle
1. Définir matrice collision (monde, joueur, NPC, objets, triggers, raycast), séparer détecteurs et corps ; statiques simplifiés, dynamiques convexes/compound, éviter mesh concave dynamique.
2. Ajuster shape à silhouette et jeu sans micro-obstacles, pivots, dimensions, masses/friction/restitution plausibles. Vérifier sol, murs, marches, portes et pickup.
3. Tester interpenetration, tunneling, vitesses, chute et objets empilés ; CCD si besoin, limites vitesse et solver selon version moteur. Pas de modification arbitraire du pas physique pour masquer défaut.
4. Optimiser nombre de bodies, sleep et zones actives, instancing objets non interactifs. Recalcul collision seulement lors changement geometry/bounds pertinent.
5. Enregistrer cas tests déterministes sur fixed timestep, tolérances, reproductions et traces ; tests en scène et isolés. Inspecter debug collision et correspondance mesh.

## Critères d’acceptation et tests
Pas de traversée surfaces critiques, actions physiques stables, couches correctes, tests de régression et performance.

## Échecs et stratégies de récupération
Collision invisible → inspecter layers/transform ; jitter → shape/masse/pas ; porte bloquée → sweep clearance.

## Exemple de mission
Remplacer façade visuelle conserve collider si même géométrie physique ; footprint modifié invalide collider et nav.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

