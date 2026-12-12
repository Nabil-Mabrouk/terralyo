---
name: npc-behaviour
description: "Construire agents de jeu autonomes crédibles, navigation, routines et dialogues sans dépendre de LLM à chaque frame."
---

# Comportements NPC

## Activation et mission
Construire agents de jeu autonomes crédibles, navigation, routines et dialogues sans dépendre de LLM à chaque frame.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
rôles NPC, lieux, navmesh, horaires, interactions, dialogue, budget CPU et IA.

## Livrables attendus
state machine/behaviour tree, routines, dialogues, paramètres et tests.

## Procédure opérationnelle
1. Définir besoins observables (marcher, attendre, saluer, travailler), horaires et destinations, state machine avec priorités et interruptions. Privilégier règles déterministes.
2. Utiliser navigation locale, chemins et évitement selon moteur, timeouts/replan, fallback si destination inaccessible ; ne pas faire téléporter sans justification visuelle.
3. Définir dialogue fini par défaut, contextes, langue, feedback et états ; LLM runtime uniquement fonctionnalité explicitement autorisée, mode offline et budget dédié.
4. Limiter fréquence des décisions, sleep/désactivation à distance, pooling ; séparer état NPC et asset personnage, persister IDs et progression.
5. Tester routines à plusieurs heures, passages étroits, blocages, interaction/cancel, save/load, performance avec nombre cible. Journaliser causes de blocage.

## Critères d’acceptation et tests
NPC rejoignent objectifs ou fallback, pas de collisions répétées ni boucle infinie, dialogue offline fonctionne, budget CPU/IA respecté.

## Échecs et stratégies de récupération
PNJ coincé → replan borné, nav check ; coût LLM runtime → remplacer par arbre de dialogue ; crowd trop dense → LOD comportement.

## Exemple de mission
Serveur café va comptoir/terrasse, salue joueur et reprend routine ; pas d'appel IA permanent.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)
- [budget](../../../contracts/budget.md)

