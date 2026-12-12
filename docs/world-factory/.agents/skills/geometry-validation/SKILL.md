---
name: geometry-validation
description: "Contrôler qualité mesh, transforms, UV, pivots, colliders et import glTF avant publication."
---

# Validation géométrique et export

## Activation et mission
Contrôler qualité mesh, transforms, UV, pivots, colliders et import glTF avant publication.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
source .blend, mesh, manifest, sockets, cible Godot, budgets et catégorie.

## Livrables attendus
rapport métriques, GLB testé, empreintes, corrections et verdict.

## Procédure opérationnelle
1. Inspecter maillages pour vertex/face dégénérés, doublons, normales incohérentes, non-manifold (tolérer surfaces ouvertes intentionnelles), dimensions, valeurs NaN, transforms et mirrored scale.
2. Vérifier UV et densité texel, overlap intentionnel, seams, normales/tangentes et matériaux ; contrôler skin, animation et pivot si applicable.
3. Exporter GLB selon options épinglées et vérifier réimport : 1 m, orientation avant, texture, animation, AABB et noms sockets. Stocker source et export séparément.
4. Valider collider simplifié et limites, LOD distances, budgets triangles/texture et sous-mesh ; vérifier objets cachés, fichiers externes et ressources manquantes.
5. Rendre turntable et gros plan, comparer avant/après, enregistrer logs et anomalies par asset ; corriger source, pas seulement dérivé, republier nouvelle version.

## Critères d’acceptation et tests
Tests mesh sans erreur critique, import moteur ouvre et rend, collision et sockets compatibles, manifest correspond aux mesures, hashes vérifiés.

## Échecs et stratégies de récupération
UV absent → unwrap contrôlé ; asset à l'envers → corriger adaptation unique ; mesh ouvert décoratif → annoter exception, ne pas fermer arbitrairement.

## Exemple de mission
Comparer AABB Blender converti et Godot avec tolérance de 1 cm pour porte.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)


## Adaptation web V2
Pour le runtime principal, transposer les étapes moteur vers Three.js/Rapier et manifests glTF ; Godot uniquement pour export natif. Lire [architecture V2](../../../docs/02-architecture.md) et [protocole de scène](../../../docs/06-data-and-api.md). Respecter identifiants stables, patch atomique et work/stable heads ; ne pas imposer de build Godot pour valider un monde web.
