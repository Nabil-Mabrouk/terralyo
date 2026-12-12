---
name: character-animation
description: "Réutiliser clips et rigs, configurer transitions, IK et animation d'interactions sans glissement ni rupture."
---

# Animation et retargeting

## Activation et mission
Réutiliser clips et rigs, configurer transitions, IK et animation d'interactions sans glissement ni rupture.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
rig, clips libres ou créés, actions, locomotion, vitesse, surfaces et sockets.

## Livrables attendus
bibliothèque de clips, state machine, mapping retarget, tests et previews.

## Procédure opérationnelle
1. Vérifier licence et compatibilité clips ; normaliser skeleton mapping, axes, rest pose, durée, fps, root motion et unité. Choisir in-place ou root motion cohérent avec contrôleur.
2. Définir états idle/walk/run/turn/interact et conditions ; transitions blend, interruption/cancel, événements animation (contact, son, pickup). Éviter transitions impossibles.
3. Retarget et tester contact pied/main, IK sur sols si utile, vitesse réelle vs cycle, collisions et proportions. Limiter coût animation NPC distants.
4. Séparer clip partagé et paramètres instance ; ne pas muter animation globale. Mettre clips versionnés et mapper contrats de rig, prévoir migration.
5. Jouer séquences extrêmes et transitions répétées, vérifier absence de pop, sliding, mesh clipping, blocage après cancel ; enregistrer capture/vidéo locale et métriques.

## Critères d’acceptation et tests
États accessibles et récupérables, pieds/mains crédibles, animation n'altère pas physics hors contrat, clips réutilisables.

## Échecs et stratégies de récupération
Glissement → synchroniser vitesse/cycle ; pose tordue → mapping/rest pose ; root motion double → un seul propriétaire déplacement.

## Exemple de mission
Ouvrir porte : main sur poignée via socket, animation déclenche transition porte, retour idle possible.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

