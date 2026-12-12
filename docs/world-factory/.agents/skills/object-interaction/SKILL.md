---
name: object-interaction
description: "Définir comportements réutilisables, contrats d'action, états, feedback, physique et sauvegarde."
---

# Interactions et composants

## Activation et mission
Définir comportements réutilisables, contrats d'action, états, feedback, physique et sauvegarde.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
entités, sockets, actions, acteur, contraintes distance/ligne de vue, state schema.

## Livrables attendus
composants d'interaction, registry, signaux, tests et états persistables.

## Procédure opérationnelle
1. Standardiser interface can_interact(actor, context), list_actions, perform(action), cancel et événements ; IDs/actions stables. Vérifier conditions, distance, visibilité, droits mode édition.
2. Implémenter composants door, pickup, switch, inspect, sit, dialogue avec états déterministes et transitions légales ; gérer animations/sons et résultat, pas logique dupliquée par objet.
3. Définir pivot charnière et sweep porte, collision et ouverture ; pickup avec masse, attachment hand socket et restitution, pas téléportation dans mur.
4. Séparer état initial et save runtime, idempotence si action répétée, gérer interactions concurrentes (NPC/joueur), cancel et indisponibilité. Interface HUD claire et accessible.
5. Tester happy path, action interdite, double press, interruption, sauvegarde, remplacement asset conservant contrat. Publier comportement versionné indépendant mesh.

## Critères d’acceptation et tests
Chaque action retourne résultat observable, pas d'état impossible, collision cohérente, tests et save passent.

## Échecs et stratégies de récupération
Porte traverse joueur → collision/sweep ; action double → debounce/state guard ; remplacement perd état → migration de composant.

## Exemple de mission
DoorBehavior v1 compatible tous modèles de porte avec hinge socket ; remplacer modèle sans perdre verrouillage.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

