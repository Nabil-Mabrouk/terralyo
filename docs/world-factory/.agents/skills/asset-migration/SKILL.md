---
name: asset-migration
description: "Mettre à niveau des références d'actifs dans des jeux sélectionnés sans modifier les versions publiées ni les autres jeux."
---

# Migration multi-projets

## Activation et mission
Mettre à niveau des références d'actifs dans des jeux sélectionnés sans modifier les versions publiées ni les autres jeux.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
versions source/cible, jeux explicitement sélectionnés, lockfiles, contraintes et sauvegardes.

## Livrables attendus
plan migration, impacts par jeu, patches et résultats, rollback et journal.

## Procédure opérationnelle
1. Interroger consumers exacts et transitifs, distinguer instances et master ; comparer interfaces, dimensions, paramètres et comportements, identifier changements de save schema.
2. Construire plan par jeu, liste des instances, anciens/nouveaux lockfiles, coût et risques ; dry run sans écriture. Obtenir scope explicite pour toute migration globale.
3. Créer patches séparés avec révisions base, vérifier versions coexistent ; adapter overrides/sockets et état via migration versionnée, snapshot avant modification.
4. Reconstruire seulement dépendances affectées, tests ciblés plus smoke global pour chaque jeu ; refuser patch si précondition stale. Ne pas publier lot partiellement sans le signaler.
5. Commit par jeu après validation, enregistrer résultats et échecs ; garder v1, backup, rollback et proposer réparation pour jeux incompatibles.

## Critères d’acceptation et tests
Jeux non sélectionnés bit-identiques pour manifests, versions et builds ; anciennes sauvegardes valides ou migration explicite ; résultats et coût par jeu.

## Échecs et stratégies de récupération
Incompatibilité majeure → adapter ou garder v1 ; rollback lot → restaurer chaque jeu selon snapshot, pas overwrite bibliothèque.

## Exemple de mission
Migrer lampadaire v1→v2 dans game-003 seulement ; game-001 reste sur v1.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

Compétences connexes : [asset-versioning](../asset-versioning/SKILL.md), [state-migration](../state-migration/SKILL.md), [regression-testing](../regression-testing/SKILL.md).

