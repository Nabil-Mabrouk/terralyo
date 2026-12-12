---
name: library-maintenance
description: "Surveiller intégrité, obsolescence, droits, stockage et backups sans supprimer actifs utilisés."
---

# Maintenance du catalogue

## Activation et mission
Surveiller intégrité, obsolescence, droits, stockage et backups sans supprimer actifs utilisés.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
manifests, CAS, lockfiles, revisions, jobs actifs, droits et métriques.

## Livrables attendus
audit, candidats obsolètes, sauvegarde vérifiée et plan maintenance.

## Procédure opérationnelle
1. Vérifier hashes périodiquement, références transitives, index FTS et paths ; reconstruire index depuis manifests si corruption, ne pas changer versions publiées.
2. Analyser usage par jeu/version, qualité, doublons, compatibilité outils et licences ; marquer deprecated avec raison et alternative, jamais suppression implicite.
3. Sauvegarder manifests, DB et blobs atteignables avec politique 3-2-1 si ressources existantes, tester restauration sur dossier isolé ; aucune solution payante imposée.
4. GC dry run avec roots lockfiles, versions publiées, saves, revisions, staging et backups ; quarantaine et autorisation explicite avant suppression. Nettoyer cache reconstructible distinctement.
5. Revalider assets après changement moteur/outil, publier nouvelles versions si nécessaire ; rapports d'espace, corruption et migrations proposées.

## Critères d’acceptation et tests
Restore testé, aucune ref épinglée cassée, GC simulation, droits conservés, index cohérent.

## Échecs et stratégies de récupération
DB/index corrompu → reconstruire depuis manifests ; blob manquant → restore ; ancien jeu utilise v1 → préserver.

## Exemple de mission
Déprécier matériau ancien, garder blob utilisé par deux jeux et proposer nouveau preset.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

