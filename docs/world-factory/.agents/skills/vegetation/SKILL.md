---
name: vegetation
description: "Distribuer espèces crédibles et variations naturelles, créer LOD/instancing, respecter circulation et climat."
---

# Végétation et paysage

## Activation et mission
Distribuer espèces crédibles et variations naturelles, créer LOD/instancing, respecter circulation et climat.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
climat, période, terrain, sol, zones, catalogue arbres/plantes, budgets.

## Livrables attendus
instances végétales, variantes, collision, LOD, masques et rapport.

## Procédure opérationnelle
1. Choisir espèces adaptées au climat et contexte entretenu/sauvage ; cataloguer tailles/maturité, palette et saison. Réutiliser assets et générateurs.
2. Distribuer par densité, règles écologiques et contraintes spatiales, seed par zone ; éviter portes/routes, lignes de vue et clipping murs. Mélanger hauteurs et groupes plausibles.
3. Utiliser MultiMesh/instances pour non-interactifs, LOD et billboards cohérents, colliders seulement pour troncs/obstacles utiles ; éviter milliers de bodies.
4. Régler vent et variation couleur/lumière, vérifier transparence/alpha et surdraw ; saison par matériaux/variants, pas régénération monde.
5. Tester navigation, collision, ombres, performance et raccords chunks. Enregistrer seed/zone pour modifications localisées.

## Critères d’acceptation et tests
Pas de flottement, espèces/style cohérents, passages libres, FPS/overdraw relevés, arbre unique remplaçable sans rebuild quartier sauf impact.

## Échecs et stratégies de récupération
Forêt uniforme → distributions groupées et variations ; végétation en travers → exclusion volumes ; alpha coûteux → LOD et simplification.

## Exemple de mission
Oliviers sur place, jardinières devant café, pas de plantes tropicales non justifiées.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

