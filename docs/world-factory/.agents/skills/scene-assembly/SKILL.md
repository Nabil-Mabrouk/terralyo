---
name: scene-assembly
description: "Transformer le monde canonique en scènes Godot et chunks indépendants, référencer prefabs et ressources au lieu de tout fusionner."
---

# Assemblage modulaire Godot

## Activation et mission
Transformer le monde canonique en scènes Godot et chunks indépendants, référencer prefabs et ressources au lieu de tout fusionner.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
registre, lockfile, chunks, prefab interfaces, budgets et template.

## Livrables attendus
scènes .tscn/.tres, mapping entités, import assets, rapport et build staging.

## Procédure opérationnelle
1. Résoudre refs exactes et matérialiser blobs dans res:// avec chemins stables ; copier/packager uniquement dépendances requises. Ne pas référencer chemin studio hors jeu final.
2. Créer scène racine, districts/chunks et sous-scènes par bâtiments, objets et intérieurs ; instancier PackedScene et ressources partagées, appliquer overrides isolés. Groupes et metadata pour interactions.
3. Appliquer transforms monde/local avec conversion axes unique, sockets, parentage et dépendances ; éviter écrasement par importer, ne pas modifier fichier dérivé à la main hors workflow.
4. Construire éclairage, audio, collisions et nav via adaptateurs par chunk ; conserver références, LOD et visibilité. Tester chargement isolé et scènes adjacentes.
5. Exporter fichiers déterministes autant que possible, hash outputs, comparer diff hors scope ; import moteur avec version stable épinglée, logs sans erreur.

## Critères d’acceptation et tests
Scènes chargent, entités résolubles, no missing dependencies, chunks raccordés, overrides n'altèrent pas instances voisines.

## Échecs et stratégies de récupération
Ressource globale mutée → localiser override ; import casse chemin → mapping stable et réimport ciblé ; monolithique → découper sans perdre IDs.

## Exemple de mission
District main-square.tscn référence café, fontaine et lampadaires ; remplacer café sans reconstruire port.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)


## Adaptation web V2
Pour le runtime principal, transposer les étapes moteur vers Three.js/Rapier et manifests glTF ; Godot uniquement pour export natif. Lire [architecture V2](../../../docs/02-architecture.md) et [protocole de scène](../../../docs/06-data-and-api.md). Respecter identifiants stables, patch atomique et work/stable heads ; ne pas imposer de build Godot pour valider un monde web.
