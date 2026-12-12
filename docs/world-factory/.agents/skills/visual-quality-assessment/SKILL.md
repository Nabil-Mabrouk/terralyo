---
name: visual-quality-assessment
description: "Inspecter réellement les captures, identifier défauts et produire tâches de correction ciblées, sans score fictif."
---

# Critique visuelle

## Activation et mission
Inspecter réellement les captures, identifier défauts et produire tâches de correction ciblées, sans score fictif.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
brief, style bible, shots fixes, images de rendu, entités, budget vision, référence.

## Livrables attendus
rapport rubric, défauts localisés avec preuves, patches proposés et comparaison.

## Procédure opérationnelle
1. Capturer scènes depuis hauteur joueur, coin rue, aérien, gros plan matériaux et intérieur, même caméra/exposition avant-après. Enregistrer entity_id mapping ou picking pour localiser défaut.
2. Évaluer rubric qualité : proportions, architecture, surfaces, lumière, contacts, cohérence, narration, détails et lisibilité ; noter 1–5 avec preuve par critère, distinguer incertitude.
3. Utiliser contrôles déterministes (floating, clipping, normals, textures) avant modèle vision ; si vision externe autorisée, réserver et envoyer ROI pertinente. Ne pas inventer ce qui n'est pas visible.
4. Transformer observation en cause hypothétique, cible, champ, impact et test ; classer par gravité et coût. Réparer une cause à la fois, itérations bornées.
5. Rerender mêmes shots, vérifier amélioration et régression ; si gain non probant, rollback. Garder validation humaine si photoréalisme subjectif.

## Critères d’acceptation et tests
Captures réelles et preuves localisées, défauts actionnables, avant/après comparable, aucun test graphique marqué sans GPU.

## Échecs et stratégies de récupération
Score sans preuve → rejeter ; modèle confond ref et sortie → labels et paths ; correction modifie trop → réduire patch scope.

## Exemple de mission
Façade B007 semble plastique : ROI indique roughness uniforme ; patch matériau, pas reconstruction bâtiment.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [quality](../../../contracts/quality.md)
- [budget](../../../contracts/budget.md)
- [production](../../../contracts/production.md)

Compétences connexes : [art-direction](../art-direction/SKILL.md), [geometry-validation](../geometry-validation/SKILL.md), [scene-patching](../scene-patching/SKILL.md), [performance-optimization](../performance-optimization/SKILL.md).

