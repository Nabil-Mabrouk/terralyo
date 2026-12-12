---
name: state-migration
description: "Préserver sauvegardes joueur/NPC/objets lors de remplacement d'assets, mises à jour et rollback."
---

# Persistance et migration d'état

## Activation et mission
Préserver sauvegardes joueur/NPC/objets lors de remplacement d'assets, mises à jour et rollback.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
save schema/version, IDs, runtime state, patch et compatibilité comportement.

## Livrables attendus
migration pure, snapshot sauvegarde, tests et rapport compatibilité.

## Procédure opérationnelle
1. Séparer état runtime (position, inventaire, porte ouverte, progression) de world canonique ; save versionné par game/revision avec IDs stables et types.
2. Identifier effets patch sur state schema, IDs, sockets et positions ; mapping explicite rename/remove/replace. Ne pas supprimer progression ni convertir silencieusement valeur incompatible.
3. Écrire migration pure et idempotente ou marquée version, backup original, validate before/after ; gérer référence supprimée avec tombstone/fallback documenté.
4. Lors changement géométrie, vérifier position joueur/NPC/objets ; si collision nouvelle, déplacer au safe spawn local validé avec trace, pas perdre inventaire. Tester load avant/après.
5. Rollback associe révision et snapshot compatible ; si migration inverse non sûre, restaurer sauvegarde antérieure et indiquer perte potentielle de progression récente avant décision.

## Critères d’acceptation et tests
Save ancienne se charge ou message clair, état porte et inventaire préservés, pas de refs orphelines, migration/rollback testés.

## Échecs et stratégies de récupération
ID supprimé → mapping/fallback ; incompatibilité majeure → save séparée et avertissement ; migration partielle → restaurer backup.

## Exemple de mission
Porte modèle remplacé mais door-01 ID et state.locked restent ; nouveau collider vérifie position joueur.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

