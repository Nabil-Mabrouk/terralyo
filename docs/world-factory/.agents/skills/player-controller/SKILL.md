---
name: player-controller
description: "Implémenter déplacement première/troisième personne, caméra, input mapping, accessibilité et collisions."
---

# Contrôleur joueur et manette

## Activation et mission
Implémenter déplacement première/troisième personne, caméra, input mapping, accessibilité et collisions.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
perspective, manette cible, capsule, vitesses, terrain, interactions et confort.

## Livrables attendus
prefab joueur réutilisable, InputMap, camera rig, tests physiques et réglages.

## Procédure opérationnelle
1. Définir actions move_x/y, look_x/y, interact, cancel, sprint, jump, pause avec joystick analogique et clavier/souris fallback ; deadzone, sensibilité, inversion Y, remapping. Ne pas utiliser IDs bouton arbitraires sans mapping moteur.
2. Implémenter CharacterBody3D et mouvement physics à delta correct, accélération/freinage, gravité, sol/pentes/marches selon moteur ; capsule adaptée hauteur, caméra sans traverser murs.
3. Orienter caméra yaw/pitch avec limites et confort, éviter jitter et vitesse dépendante FPS. Gérer focus, pause, déconnexion/reconnexion manette, menus navigables et prompts boutons.
4. Connecter interaction ray/shape cast, distance et cible visibles, priorité et annulation ; séparer mode jeu et édition pour éviter modification accidentelle.
5. Tester input synthétique et manette physique si disponible, deadzone, diagonale normalisée, frame rates, escaliers, portes, collisions, chute et respawn. Indiquer matériel non testé.

## Critères d’acceptation et tests
Contrôles complets sur parcours, pas de traversée mur ni drift, actions joignables sans souris, caméra confortable, tests documentés.

## Échecs et stratégies de récupération
Drift → deadzone/calibration ; caméra traverse → collision spring arm/position ; périphérique absent → test synthétique seulement, statut physique not_run.

## Exemple de mission
Stick gauche déplacement, droit caméra, A interagir, B annuler, triggers sprint/zoom paramétrables.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

Compétences connexes : [physics](../physics/SKILL.md), [object-interaction](../object-interaction/SKILL.md), [automated-playtesting](../automated-playtesting/SKILL.md).

