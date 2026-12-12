---
name: save-game
description: "Créer sauvegarde locale portable, versionnée, atomique et testée ; isoler monde statique et état joueur."
---

# Sauvegarde et progression

## Activation et mission
Créer sauvegarde locale portable, versionnée, atomique et testée ; isoler monde statique et état joueur.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
game ID, revision, état joueur, inventory, NPC/objets, paramètres et schema.

## Livrables attendus
save schema, serializer, slots, backup et tests.

## Procédure opérationnelle
1. Définir champs nécessaires et IDs stables, version schema, timestamp et révision ; ne pas sérialiser scène entière ni chemins absolus. Séparer préférences contrôleur des états monde.
2. Écrire fichier temporaire, validation, fsync/rename selon OS ; garder dernier backup valide, checksum et limites taille. Ne pas stocker secrets ni payload exécutable.
3. Charger en staging, vérifier schema et refs, migrer via skill state-migration, refuser save corrompue proprement. Charger world puis appliquer state, safe position.
4. Gérer autosave aux checkpoints, slots manuels, annulation et erreurs disque ; ne pas bloquer gameplay, protéger concurrence. Préserver saves de jeux indépendants.
5. Tester save/load, crash pendant write, version ancienne, manque espace et corruption ; vérifier inventaire, interactions et paramètres.

## Critères d’acceptation et tests
Sauvegarde restaurable, corruption n'efface pas dernière valide, migration testée, aucune donnée secrète.

## Échecs et stratégies de récupération
Disque plein → garder save précédente ; version future → message clair ; spawn invalide → fallback safe documenté.

## Exemple de mission
Joueur a ouvert porte café et pris tasse, save/reload préserve ces états après patch matériau.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

