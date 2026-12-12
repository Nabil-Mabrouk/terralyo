---
name: vehicle-system
description: "Créer véhicules réutilisables, conduite, entrée/sortie, physique et collisions si scope le demande."
---

# Véhicules et déplacement

## Activation et mission
Créer véhicules réutilisables, conduite, entrée/sortie, physique et collisions si scope le demande.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
type véhicule, routes, rig/sockets, physique moteur, contrôleur, performance.

## Livrables attendus
prefab véhicule, input context, état, collision et tests route.

## Procédure opérationnelle
1. Chercher modèle et comportement existants ; définir échelle, empattement, roues, siège, points entrée/sortie et collision simplifiée. Distinguer véhicule décoratif et conduisible.
2. Choisir modèle physique adapté au jeu (arcade ou simulation), masse/centre, suspension, steering, accélération et freinage ; tester sur terrain cible.
3. Gérer interaction entrée/sortie, changement caméra et input context, porte et position sûre de sortie ; si espace occupé, annuler ou choisir alternative validée.
4. Intégrer routes, limites, collisions joueur/NPC, reset et sauvegarde ; pooling et désactivation des véhicules non actifs.
5. Tester conduite, freinage, pentes, virages, sortie bloquée, crash/respawn, performance ; ne pas promettre réalisme simulation non validé.

## Critères d’acceptation et tests
Entrée/sortie sûre, contrôle stable, pas de traversée géométrie, état sauvegardé, budget respecté.

## Échecs et stratégies de récupération
Véhicule instable → centre masse/pas physique ; sortie dans mur → test clearance ; scope non requis → décor seulement clairement marqué.

## Exemple de mission
Scooter interactif optionnel ; même chassis et input système dans plusieurs jeux.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

