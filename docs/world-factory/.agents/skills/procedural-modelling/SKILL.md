---
name: procedural-modelling
description: "Développer des générateurs déterministes et réutilisables, avec paramètres validés, seeds, tests et versionnage."
---

# Générateurs Blender

## Activation et mission
Développer des générateurs déterministes et réutilisables, avec paramètres validés, seeds, tests et versionnage.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
schéma paramètres, unités/axes, assets modules, version Blender, seed, budget mesh.

## Livrables attendus
script/Geometry Nodes versionné, sources, artefacts cacheables, tests, documentation.

## Procédure opérationnelle
1. Définir domaine paramètres, contraintes et défauts ; distinguer géométrie, matériaux et layout, valider avant exécution. Préférer composants composables plutôt que script gigantesque.
2. Utiliser Python bpy en processus isolé avec scène vierge et args explicites ; ne pas dépendre du contexte UI ou sélection. Seed RNG séparé par composant, noms et IDs stables.
3. Construire mesh/instances, normals, UVs, pivots, matériaux et sockets ; appliquer transforms nécessaires sans perdre unités. Éviter modificateurs non appliqués qui changent au runtime/export.
4. Exporter sources et GLB, metadata et hashes, logs, mesure triangles ; cache key inclut script, Blender, paramètres, seed et dépendances. Vérifier fichiers avant hit.
5. Tester défaut/min/max, paramètres invalides, reproductibilité sémantique et hash si déterministe, non-intersection, rendu et import moteur. Ne pas promettre identité bit-à-bit entre GPU/versions.
6. Publier générateur versionné séparément des résultats ; les anciennes instances conservent leur version. Préparer migration explicite si interface change.

## Critères d’acceptation et tests
Trois variants distincts, mêmes entrées reproduisent géométrie dans tolérance, paramètres invalides rejetés, aucun side effect hors staging.

## Échecs et stratégies de récupération
Export modifié par version Blender → épingler et revalider ; géométrie invalide aux extrêmes → resserrer domaine et test régression.

## Exemple de mission
Paramètres porte : largeur, hauteur, arche, panneau, charnière, usure ; matériau modifiable sans rebuild mesh.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

