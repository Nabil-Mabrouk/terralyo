---
name: dialogue-system
description: "Concevoir dialogues réutilisables, sous-titres, menus à la manette et transitions sûres avec les NPC."
---

# Dialogue et UI d'interaction

## Activation et mission
Concevoir dialogues réutilisables, sous-titres, menus à la manette et transitions sûres avec les NPC.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
NPC roles, langues, objectifs, state schema, contrôleur, voix/audio disponibles.

## Livrables attendus
graph dialogue versionné, UI, localisations, actions, tests et assets audio.

## Procédure opérationnelle
1. Définir dialogue fini par défaut : nodes, choices, conditions, conséquences, cancel et fin ; IDs stables et textes séparés des transitions. Réutiliser templates.
2. Associer sous-titres lisibles, voix libre ou synthèse locale optionnelle, timing et lip sync si pertinent ; afficher choix navigables au joystick, feedback focus, retour et pause.
3. Valider graphe et états, éviter branches orphelines, boucles sans sortie et mutations répétées ; actions idempotentes, localisations et fallback langue.
4. Si dialogue IA runtime explicitement demandé, isoler routeur et budget distinct, pas d'appel à chaque frame, fallback offline et consentement données ; ne jamais donner au modèle droit de modifier monde hors API.
5. Tester toutes branches obligatoires, cancel, reprise, sauvegarde, inputs synthétiques/physiques et voix ; publier dialogue/voix séparément pour modification audio locale.

## Critères d’acceptation et tests
Tous choix joignables et cancel possible, pas de softlock, état préservé, offline par défaut, coût externe traçable si autorisé.

## Échecs et stratégies de récupération
Texte trop long → pagination/subtitles ; branche incohérente → validation graphe ; voix indisponible → sous-titres explicites.

## Exemple de mission
Serveur café propose bonjour, menu, au revoir ; changer voix ne touche pas mesh NPC.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)
- [budget](../../../contracts/budget.md)

