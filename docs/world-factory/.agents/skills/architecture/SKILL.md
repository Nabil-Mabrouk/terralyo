---
name: architecture
description: "Concevoir et générer bâtiments crédibles, modulaires, paramétrables, réutilisables et compatibles gameplay."
---

# Architecture et bâtiments

## Activation et mission
Concevoir et générer bâtiments crédibles, modulaires, paramétrables, réutilisables et compatibles gameplay.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
footprint, usage, région, époque, niveaux, accès, style, assets et budget.

## Livrables attendus
bâtiment source, GLB/prefab, sous-entités, sockets, collision, LOD, manifest.

## Procédure opérationnelle
1. Chercher bâtiments/kit de fenêtres, portes et toits existants ; sélectionner archetype adapté à fonction et dimensions. Définir volumes, épaisseur murs, planchers, trame verticale et accès.
2. Construire façade avec ouvertures réelles si accessibles ; linteaux, seuils, appuis, joints, supports de balcons, évacuation et logique toit. Utiliser échelles plausibles (porte env. 0,9×2,1 m comme défaut, adapter au contexte).
3. Séparer structure, façade, toit, fenêtres, portes et intérieur en composants identifiables ; définir sockets transformés (doorway, hinge, window, roof, street), garder pivots et AABB.
4. Appliquer PBR avec UVs métriques, matériaux adaptés et usure localisée (bas murs, écoulement, joints). Variations par seed et paramètres, pas bruit aléatoire sur tout.
5. Générer collision simplifiée, LOD préservant silhouette et interfaces, export ; tester orientation, non-intersection, accès, intérieur, échelle et rendu depuis 4 angles.
6. Enregistrer sources éditables, générateur et version, paramètres, dépendances exactes ; publier candidat seulement après QA/licence. Si amélioration instance, ne pas modifier master.

## Critères d’acceptation et tests
Géométrie valide, appuis/sockets connectés, accès testés, pas de façade aveugle d'intérieur annoncé, collision et LOD validés.

## Échecs et stratégies de récupération
Balcon flotte → supports ou retrait ; porte collée au mur → vérifier ouverture/socket ; aspect répétitif → variations contrôlées sans changer empreintes.

## Exemple de mission
Café à 2 étages, façade enduit, volets, terrasse, intérieur ; remplacer enduit sans régénérer plan ni toit.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

Compétences connexes : [procedural-modelling](../procedural-modelling/SKILL.md), [materials-pbr](../materials-pbr/SKILL.md), [geometry-validation](../geometry-validation/SKILL.md), [asset-search](../asset-search/SKILL.md).

