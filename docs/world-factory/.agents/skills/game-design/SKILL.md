---
name: game-design
description: "Transformer exploration en gameplay réutilisable, définir objectifs, feedback, progression et limites sans surdévelopper."
---

# Boucle de jeu et systèmes

## Activation et mission
Transformer exploration en gameplay réutilisable, définir objectifs, feedback, progression et limites sans surdévelopper.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
brief, public, genre, lieux, interactions et contraintes.

## Livrables attendus
game loop, mécaniques, exigences, state machine, tests et template.

## Procédure opérationnelle
1. Définir verbes joueur (explorer, observer, manipuler, parler), boucle minute et session, objectifs et feedback. Distinguer sandbox sans missions et jeu à progression, ne pas inventer scope coûteux.
2. Composer mécaniques existantes depuis bibliothèque (interaction, inventory, dialogue, quest, timer), contrats et états ; créer nouveaux comportements seulement si manquants.
3. Concevoir parcours et onboarding joystick, affordances visuelles/audio, erreurs récupérables, accessibilité (remap, sensibilité, sous-titres si dialogue).
4. Définir progression et sauvegarde, fail/win/cancel, événements et tests ; pas de dépendance IA runtime sans autorisation explicite. Prototyper boucle greybox.
5. Tester avec parcours et temps réel, évaluer lisibilité/engagement, corriger scope local. Publier systèmes réutilisables versionnés avec exemples.

## Critères d’acceptation et tests
Boucle jouable, objectifs/feedback clairs, contrôleur suffit, pas d'état bloqué, save et tests.

## Échecs et stratégies de récupération
Monde joli sans action → ajouter interaction motivée ; scope trop large → une boucle solide ; objectif ambigu → UI et affordance.

## Exemple de mission
Explorer village, trouver café, ouvrir porte, parler au serveur et découvrir une vue ; pas de combat ajouté sans brief.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

