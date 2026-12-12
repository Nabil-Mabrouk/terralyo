---
name: world-design
description: "Convertir une intention courte en monde structuré, jouable et cohérent, définir périmètre et critères d'acceptation."
---

# Conception et brief du monde

## Activation et mission
Convertir une intention courte en monde structuré, jouable et cohérent, définir périmètre et critères d'acceptation.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
prompt, genre, public, environnement, plateforme, hardware, contraintes de coût, bibliothèque.

## Livrables attendus
world.json, brief artistique et gameplay, exigences d'actifs, gates et hypothèses.

## Procédure opérationnelle
1. Déduire période, région, topographie, échelle, densité, caméra, climat et rythme d'exploration. Définir les activités et interactions observables, pas seulement la beauté des captures.
2. Choisir un vertical slice avec entrée, parcours, point de repère, lieu interactif, destination. Fixer limites du monde et zones réservées à extension ; éviter un océan de contenu inaccessible.
3. Fixer seed, dimensions, unités, budgets CPU/GPU, nombre d'intérieurs, objets interactifs et NPC. Indiquer ce qui est cible et non mesure. Établir plan d'actifs avec recherche catalogue.
4. Créer exigences testables (ouvrir porte, entrer dans café, déplacer objet, entendre ambiance, naviguer joystick). Définir limites et non-objectifs, niveau de réalisme et références.
5. Verrouiller brief/révision ; changements ultérieurs = patches, pas réinterprétation du monde. Documenter décisions autonomes réversibles.

## Critères d’acceptation et tests
Schéma valide, parcours cohérent, chaque exigence correspond à un test et une catégorie d'asset ; pas de zone prétendument accessible sans géométrie.

## Échecs et stratégies de récupération
Brief trop ambitieux → réduire zone et densité, conserver ambition visuelle ; références contradictoires → choisir direction et noter hypothèse.

## Exemple de mission
Ville méditerranéenne 150x150 m, place, 2 intérieurs, 20 interactions ; cible 1080p30 sur matériel relevé.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

Compétences connexes : [game-design](../game-design/SKILL.md), [urban-planning](../urban-planning/SKILL.md), [art-direction](../art-direction/SKILL.md), [greybox](../greybox/SKILL.md).

- [examples/world.example.json](../../../examples/world.example.json)
