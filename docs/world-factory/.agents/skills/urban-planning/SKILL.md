---
name: urban-planning
description: "Concevoir rues, parcelles, places, relief et réseaux de circulation crédibles, accessibles et extensibles."
---

# Urbanisme et circulation

## Activation et mission
Concevoir rues, parcelles, places, relief et réseaux de circulation crédibles, accessibles et extensibles.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
emprise, terrain, style, densité, routes, destinations, taille capsule joueur, éventuelle source GIS.

## Livrables attendus
graphe routier, polygones parcelles, espaces publics, chunks, raccords et parcours.

## Procédure opérationnelle
1. Poser repères et destinations, réseau principal puis secondaire, connexions piétonnes, vues et limites. Dessiner géométrie en mètres ; différencier largeur fonctionnelle des voies et trottoirs.
2. Construire parcelles non chevauchantes avec accès à voie, retraits, niveaux, orientation façades et fronts actifs. Réserver espaces techniques, intérieurs et escaliers.
3. Confronter au terrain : pente, nivellement, murs de soutènement et seuils ; conserver couloirs de circulation suffisants et éviter cul-de-sac involontaires.
4. Générer greybox et vérifier connectivité du graphe, intersection et aire libre ; parcourir du spawn vers chaque destination par joueur et NPC si nécessaire.
5. Stocker frontières et sockets routiers de chunks, versionner parcelles ; modification d'une rue invalide les raccords et voisins, pas toute la ville par défaut.

## Critères d’acceptation et tests
Pas de footprint qui coupe une rue, accès testés, au moins une boucle d'exploration, raccords continus, échelles et pentes documentées.

## Échecs et stratégies de récupération
Rue bloquée → modifier localement lot ou raccord ; générateur répétitif → ajuster hiérarchie et formes irrégulières cohérentes.

## Exemple de mission
Place centrale reliée à trois ruelles et une rue principale, deux passages vers les intérieurs.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

