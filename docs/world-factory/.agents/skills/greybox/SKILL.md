---
name: greybox
description: "Construire un niveau simplifié avant détails, tester échelle, déplacements, parcours et interactions structurelles."
---

# Prototype spatial jouable

## Activation et mission
Construire un niveau simplifié avant détails, tester échelle, déplacements, parcours et interactions structurelles.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
plan urbain, gameplay, capsule, dimensions, template joueur.

## Livrables attendus
scène greybox, placeholders identifiés, parcours enregistrés, rapport G1.

## Procédure opérationnelle
1. Créer volumes simples avec IDs finaux, colliders, entrées, niveaux, escaliers, zones interdites et repères ; matériaux neutres codés par fonction, pas assets finaux.
2. Instancier player template avec hauteur/accélération/joystick réalistes, spawn dégagé, limites et récupération. Construire au moins un intérieur accessible.
3. Enregistrer parcours de test entre destinations, vérifier distances/temps et visibilité ; tester passages étroits, seuils, escaliers, murs et limites.
4. Mesurer charge initiale et repérer zones susceptibles de coûter trop ; valider structure avant génération massive. Préparer sockets et AABB pour substitution future.
5. Remplacer placeholders par actifs sans changer IDs et interfaces ; changement de plan = patch versionné, conserver comparaison.

## Critères d’acceptation et tests
100 % destinations obligatoires joignables dans le greybox, collisions et controller logique testés, aucun placeholder non marqué.

## Échecs et stratégies de récupération
Niveau joli mais impossible à parcourir → retour urbanisme ; scale incorrect → corriger avant assets, éviter compensation globale du joueur.

## Exemple de mission
Cinq boîtes bâtiments, place, café intérieur et deux portes fonctionnelles, puis seulement détailler façade.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [quality](../../../contracts/quality.md)
- [production](../../../contracts/production.md)

