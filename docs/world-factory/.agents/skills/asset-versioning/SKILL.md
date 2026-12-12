---
name: asset-versioning
description: "Gérer versions immuables, compatibilité, lockfiles, dépendances et migrations explicites multi-jeux."
---

# Versions et verrouillage

## Activation et mission
Gérer versions immuables, compatibilité, lockfiles, dépendances et migrations explicites multi-jeux.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
asset parent, nouvelle version, interfaces, dépendances, jeux consommateurs et changements.

## Livrables attendus
version publiée immuable, changelog, lockfile exact, compatibilité et proposition migration.

## Procédure opérationnelle
1. Comparer contrats avant/après : dimensions, sockets, paramètres, comportements, format ; classification semver indicative patch défaut, minor ajout compatible, major rupture. Toute nouvelle révision de contenu reçoit une version.
2. Capturer manifest et blobs immuables, versions exactes transitives et hash ; détecter dépendance absente/cycle de build. Lockfile autorise plusieurs versions du même ID.
3. Publier avec transaction CAS et test concurrence ; indexer versions, parent/derivation et changelog. Ne jamais utiliser latest en build reproductible.
4. Pour migration, inventorier consommateurs, simuler impact et conflits, tester projet par projet ; conserver anciennes versions, sauvegardes et rollback. Demander scope explicite pour plusieurs jeux.
5. Vérifier build avec lockfile hors studio, aucune résolution flottante ; tester révision précédente et version nouvelle coexistantes.

## Critères d’acceptation et tests
Jeu A reste sur v1 après publication v2, jeu B peut adopter v2, rollback possible, dépendances transitives disponibles.

## Échecs et stratégies de récupération
Version existante modifiée → refuser ; major rompt socket → adaptateur ou garder ancienne ; lockfile incomplet → build bloqué.

## Exemple de mission
Table v1.1 améliore matériau ; v2 change empreinte, migration n'est jamais automatique.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

- [examples/asset-lock.example.json](../../../examples/asset-lock.example.json)
