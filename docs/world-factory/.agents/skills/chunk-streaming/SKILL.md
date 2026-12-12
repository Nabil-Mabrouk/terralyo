---
name: chunk-streaming
description: "Gérer zones/chunks, chargement, LOD, raccords et modifications indépendantes pour monde extensible."
---

# Découpage et streaming du monde

## Activation et mission
Gérer zones/chunks, chargement, LOD, raccords et modifications indépendantes pour monde extensible.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
bounds monde, densité, destinations, budgets mémoire, zones et dépendances.

## Livrables attendus
index chunks, scènes et règles streaming, transitions, tests.

## Procédure opérationnelle
1. Définir taille de chunk selon densité et coût mesuré, frontières stables, ownership par entité ; objets traversants ont owner unique et refs spatiales.
2. Préparer scènes/ressources dépendances, chargement asynchrone/préchargement selon API moteur, hysteresis et zones persistantes (joueur, état NPC). Ne pas libérer ressources encore référencées.
3. Aligner terrain/roads/nav, sockets et lumière aux frontières, tester à plusieurs vitesses et directions. Utiliser LOD à distance et culling sans popup excessif.
4. Évaluer patch old/new AABB, invalider chunks concernés et voisins justifiés ; préserver états hors chunk, gérer migration d'entité entre zones.
5. Mesurer temps load, frame spikes, RAM/VRAM, transitions et parcours ; fallback chargement synchrone limité sur petite scène si plus robuste.

## Critères d’acceptation et tests
Pas de trou/collision à frontière, temps et mémoire mesurés, état persiste unload/reload, modification chunk n'altère pas autres hors impact.

## Échecs et stratégies de récupération
Pop visible → précharge/hysteresis ; doubles entités → owner stable ; leak mémoire → références et lifecycle.

## Exemple de mission
Place centrale et port en chunks, réparer façade place sans recharger géométrie port.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

