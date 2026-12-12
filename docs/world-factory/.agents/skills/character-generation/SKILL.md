---
name: character-generation
description: "Créer ou réutiliser personnages crédibles, riggés, compatibles animation, performance et droits."
---

# Personnages et rigs

## Activation et mission
Créer ou réutiliser personnages crédibles, riggés, compatibles animation, performance et droits.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
brief personnage, rôle, époque, échelle, rig cible, assets et budget.

## Livrables attendus
personnage source, GLB/prefab, rig, materials, LOD, colliders et manifeste.

## Procédure opérationnelle
1. Chercher corps, vêtements, rigs et variantes existants ; choisir diversité crédible, proportions et tenue selon contexte, sans copier une personne réelle sans droit.
2. Standardiser squelette, noms bones et rest pose, proportions, skin weights, orientation et unités ; vêtements avec marges anti-clipping. Définir sockets mains/tête et capsule.
3. Préparer LOD mesh et textures, matériaux peau/vêtements, cheveux simplifiés pour budget ; conserver source éditable. Tester animations de base et déformations extrêmes.
4. Exporter rig et morphs nécessaires, tester import, animation, collision et nav ; preview neutre et en scène. Si génération IA, vérifier provenance et droits de modèle/sorties.
5. Publier personnage et pièces réutilisables séparément, variantes par paramètres ; changement de tenue ne modifie pas identité ni état NPC.

## Critères d’acceptation et tests
Pas de déformation majeure, pieds au sol, animation et rig compatibles, budget mesuré, droits clairs.

## Échecs et stratégies de récupération
Rig incompatible → retarget/adaptateur ; clipping → poids/maillage ; modèle trop lourd → LOD et texture atlas.

## Exemple de mission
Trois NPC méditerranéens avec un rig commun et vêtements distincts, mêmes cycles de marche.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

