---
name: weather
description: "Modifier ambiance et environnement par presets/composants réversibles sans recréer la géométrie inutilement."
---

# Météo, saisons et cycle temporel

## Activation et mission
Modifier ambiance et environnement par presets/composants réversibles sans recréer la géométrie inutilement.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
climat, time-of-day, saisons, assets, shaders, audio, performance.

## Livrables attendus
système météo paramétrable, états et transitions, dependencies et tests.

## Procédure opérationnelle
1. Définir états (sec, pluie, brouillard, nuit) et transitions, seed et temps simulation ; séparer paramètres environnement de géométrie.
2. Mettre à jour ciel, soleil, intensité, fog, wind, wetness, particules, audio ; matériaux mouillés via override/shader contrôlé, éviter pluie intérieure via volumes.
3. Gérer saison par variantes végétales et matériaux, accumulation neige seulement si scope et collisions définis ; changement significatif entraîne impact nav/geometry.
4. Limiter particules, ombres et transparence selon profil GPU ; rendre météo lisible et confort joueur, transitions graduelles sans flash.
5. Enregistrer presets réutilisables, tester transitions, sauvegarde/chargement et coexistence avec intérieurs ; vérifier hashes géométrie pour pluie simple.

## Critères d’acceptation et tests
Aucune pluie en intérieur, audio/visuel cohérents, transitions et save, géométrie préservée sauf exception déclarée.

## Échecs et stratégies de récupération
Fog masque navigation → réduire densité ; lumière baked incompatible → preset dynamique ou rebake justifié ; performance → budget particules.

## Exemple de mission
Transformer été sec en soirée pluvieuse : ciel, pluie, sons, roughness et lights, pas rebuild des bâtiments.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

