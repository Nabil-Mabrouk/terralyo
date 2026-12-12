---
name: entity-registry
description: "Maintenir identités stables, hiérarchie, transform, composants, interfaces et états pour chaque élément modifiable."
---

# Registre d'entités et sémantique

## Activation et mission
Maintenir identités stables, hiérarchie, transform, composants, interfaces et états pour chaque élément modifiable.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
monde, assets verrouillés, IDs, transforms, parents, composants, états initiaux.

## Livrables attendus
registre canonique, index spatial, mapping moteur ↔ entity_id et validation intégrité.

## Procédure opérationnelle
1. Attribuer IDs immuables namespacés dès greybox ; ne pas utiliser chemin Godot/nom de mesh comme identité. Distinguer parents physiques/logiques et dépendances de build.
2. Stocker transform, AABB monde, asset_ref, overrides, composants (render/collision/audio/interact/nav), interfaces et sockets. L'état runtime est séparé et référencé par ID.
3. Valider parents/références, cycles interdits hiérarchie, collisions IDs, unités et limites paramètres ; maintenir index spatial et requêtes type/tag/zone.
4. Générer scènes dérivées avec metadata entity_id et mapping hit collider→entité logique ; préserver ID en remplaçant mesh, version et détails.
5. Appliquer changement par patch avec révision base ; mise à jour index et mapping, vérification des enfants et dépendances. Supprimer via tombstone si saves référencent l'ID.

## Critères d’acceptation et tests
Sélection d'un collider renvoie ID stable, après patch même ID et état compatible, refs sans orphelins, autres entités inchangées.

## Échecs et stratégies de récupération
ID dérivé d'un nom modifié → migration vers stable ; hiérarchie cycle → rejeter ; enfant perdu → reconstruire mapping.

## Exemple de mission
cafe-007/facade et cafe-007/door-01 indépendants, portes gardent ID même si façade change.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)

Compétences connexes : [scene-assembly](../scene-assembly/SKILL.md), [entity-selection](../entity-selection/SKILL.md), [scene-patching](../scene-patching/SKILL.md).

- [examples/entity.example.json](../../../examples/entity.example.json)
- [contracts/entity.schema.json](../../../contracts/entity.schema.json)

## Adaptation web V2
Pour le runtime principal, transposer les étapes moteur vers Three.js/Rapier et manifests glTF ; Godot uniquement pour export natif. Lire [architecture V2](../../../docs/02-architecture.md) et [protocole de scène](../../../docs/06-data-and-api.md). Respecter identifiants stables, patch atomique et work/stable heads ; ne pas imposer de build Godot pour valider un monde web.
