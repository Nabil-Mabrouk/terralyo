---
name: terrain-generation
description: "Générer relief, surfaces au sol, routes et raccords de chunks sans ruptures ni collision défectueuse."
---

# Terrain et sols

## Activation et mission
Générer relief, surfaces au sol, routes et raccords de chunks sans ruptures ni collision défectueuse.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
plan, heightfield/seed, niveaux seuils, climat, matériaux, budgets, marges de chunks.

## Livrables attendus
terrain mesh/heightfield, couches matériaux, colliders, splines, masques, nav sources.

## Procédure opérationnelle
1. Définir résolution métrique utile, seed et profil hauteur ; limiter bruit haute fréquence dans zones jouables. Préserver points de repère et altitudes de routes/entrées.
2. Échantillonner bordures partagées, générer LOD et transitions sans cracks ; aligner eau, bordures et seuils. Adapter collision de terrain aux zones praticables.
3. Appliquer masques pente/altitude/usage, PBR à échelle correcte, transitions sol/pavés/terre ; éviter répétition par variation contrôlée. Prévoir drainage visuel et logique relief.
4. Vérifier pentes franchissables, marches, absence de trous et z-fighting ; tests traversée interchunks et sous-sol. Enregistrer AABB et dépendances spatiales pour invalidation locale.
5. Sur patch, recalculer seulement zone + marge, raccords et nav affectés ; comparer bordures/hauteurs hors scope, rebake éclairage si nécessaire.

## Critères d’acceptation et tests
Pas de fissure visible ou collision traversable, test 3 traversées, raccords stables, texture à l'échelle, footprint hash voisin non changé sans raison.

## Échecs et stratégies de récupération
Terrain trop dense → LOD et échantillonnage ; entrée flotte → ajuster seuil/terrain en transaction, pas déplacer le bâtiment arbitrairement.

## Exemple de mission
Aplanir terrasse café, conserver relief autour et recalculer les 2 chunks voisins impactés.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

