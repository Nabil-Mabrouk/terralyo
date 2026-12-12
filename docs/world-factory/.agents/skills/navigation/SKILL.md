---
name: navigation
description: "Générer navmeshes régionales, routes NPC et tests d'accès, gérer invalidation locale des changements spatiaux."
---

# Navigation et accessibilité

## Activation et mission
Générer navmeshes régionales, routes NPC et tests d'accès, gérer invalidation locale des changements spatiaux.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
géométrie praticable, colliders, agent radius/height, pentes/marches, chunks, portes, destinations.

## Livrables attendus
nav regions, liens, graph de parcours et tests.

## Procédure opérationnelle
1. Définir profils agents et paramètres bake selon version Godot ; sources géométriques explicitement groupées, exclure décor non praticable et surfaces interdites.
2. Découper régions avec raccords/marges cohérents, aligner bordures et niveaux, liens pour portes/escaliers si nécessaires. Conserver IDs, bounds et version.
3. Bake dans staging, vérifier coût/voxel résolution, attendre synchronisation navigation server avant requêtes. Tester chemins entre spawn et destinations, passage narrow, dynamic obstacles.
4. Pour patch, intersecter old/new AABB + marge agent, invalider régions/voisins concernés et chemins ; si topology globale change, élargir explicitement. Matériau seul ne déclenche pas nav.
5. Tester accessibilité joueur par parcours physique séparé du nav NPC ; mesurer path success, temps calcul, stuck et fallback. Journaliser erreurs et route reproductible.

## Critères d’acceptation et tests
100 % destinations requises joignables ou exception déclarée, raccords traversables, aucun path à travers mur, tests local/voisins.

## Échecs et stratégies de récupération
Nav vide → source/group/bake ; chemin traverse porte fermée → lien conditionnel/replan ; bake énorme → chunks et résolution mesurée.

## Exemple de mission
Déplacer café 1 m : recalcul nav région place et frontière, pas district port hors influence.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

Compétences connexes : [physics](../physics/SKILL.md), [dependency-analysis](../dependency-analysis/SKILL.md), [chunk-streaming](../chunk-streaming/SKILL.md).


## Adaptation web V2
Pour le runtime principal, transposer les étapes moteur vers Three.js/Rapier et manifests glTF ; Godot uniquement pour export natif. Lire [architecture V2](../../../docs/02-architecture.md) et [protocole de scène](../../../docs/06-data-and-api.md). Respecter identifiants stables, patch atomique et work/stable heads ; ne pas imposer de build Godot pour valider un monde web.
