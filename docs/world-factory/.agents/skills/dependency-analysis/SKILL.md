---
name: dependency-analysis
description: "Construire graphe de dépendances typées et spatiales, calculer le plus petit ensemble valide à reconstruire."
---

# Analyse d'impact

## Activation et mission
Construire graphe de dépendances typées et spatiales, calculer le plus petit ensemble valide à reconstruire.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
patch, old/new values et AABB, graphe source→consommateur, chunks, cache et bakes.

## Livrables attendus
impact set justifié, DAG de tâches invalidées, exclusions et tests.

## Procédure opérationnelle
1. Classer changement par champ : transform, geometry, bounds, socket, material, audio, behaviour, state, nav, lighting ; calculer old/new footprints et interfaces.
2. Parcourir arêtes consommateur annotées par champs ; propager les champs produits, pas seulement ID. Inclure dépendances transitives et versions de schémas/générateurs ; détecter cycles de build.
3. Requête spatiale old/new bounds + marges : collision, routes, nav régions voisines, ombres/probes/bakes, voisins sockets. Distinguer dépendance de validation et de reconstruction.
4. Séparer dérivés à reconstruire, assets à réimporter, scènes à retester et artefacts inchangés. Pour changement audio gain, éviter géométrie ; pour footprint, inclure nav/collision et voisins.
5. Émettre plan avec raison par noeud, hashes baseline et coût estimé ; élargir si graphe incomplet au lieu de déclarer isolation garantie. Vérifier diff après build.

## Critères d’acceptation et tests
Fixtures material-only/audio-only/geometry+bounds, impact minimal valide, aucune référence cassée ; test cycles et dépendance manquante.

## Échecs et stratégies de récupération
Cache stale → invalider sur hash/version ; impact trop large → raffiner champs ; edge manquante → ajouter et retest, rebuild scope sûr.

## Exemple de mission
Enduit modifié invalide matériau et preview, lumière baked si dépend ; collider/nav non invalidés par défaut.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

Compétences connexes : [entity-registry](../entity-registry/SKILL.md), [incremental-build](../incremental-build/SKILL.md), [navigation](../navigation/SKILL.md), [regression-testing](../regression-testing/SKILL.md).

- [examples/dependencies.example.json](../../../examples/dependencies.example.json)
- [tools/studio_core.py](../../../tools/studio_core.py)
- [tests/test_studio_core.py](../../../tests/test_studio_core.py)
