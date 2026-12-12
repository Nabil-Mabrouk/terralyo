---
name: rollback-recovery
description: "Revenir à dernière révision validée, reprendre tâches, gérer annulation et crash sans corruption ni double coût."
---

# Récupération et rollback

## Activation et mission
Revenir à dernière révision validée, reprendre tâches, gérer annulation et crash sans corruption ni double coût.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
révisions, checkpoints, staging, ledger, snapshots, logs et états workers.

## Livrables attendus
révision restaurée ou run repris, preuves intégrité et état réservations.

## Procédure opérationnelle
1. Checkpoint avant opération coûteuse et après validation, enregistrer IDs, hashes, état DAG, révision, staging, réservations et process info. Sauvegarder manifests et blobs nécessaires.
2. Sur crash, vérifier pointeur courant, journal commit et hash ; réconcilier staging vs publié, compléter commit idempotent ou abandonner. Ne pas considérer fichier présent comme tâche validée.
3. Reprendre uniquement tâches non validées/invalidées ; réutiliser outputs vérifiés. Appel IA interrompu conserve réservation, rapprocher provider avant retry ; ne pas facturer deux fois.
4. Pour rollback, créer nouvelle révision pointant snapshot précédent plutôt que réécrire histoire, restaurer dépendances et état compatible, revalider smoke. Conserver build précédent.
5. Pause/cancel : stopper nouveaux jobs, terminer worker proprement ou tuer selon délai, conserver preuves et dernière version jouable ; rapporter coût restant inconnu.

## Critères d’acceptation et tests
Crash avant/après commit simulé, reprise sans doublon, rollback hash égal cible, réservations non libérées sans preuve.

## Échecs et stratégies de récupération
Snapshot corrompu → backup vérifié, bloquer publication ; save incompatible → restaurer compatible ; process orphelin → isoler et stop.

## Exemple de mission
Blender plante pendant façade : jeu publié inchangé, reprise depuis inputs validés, coût modèle précédent conservé.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [reporting](../../../contracts/reporting.md)
- [budget](../../../contracts/budget.md)

