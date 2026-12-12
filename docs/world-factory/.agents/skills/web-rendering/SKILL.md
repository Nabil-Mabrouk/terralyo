---
name: web-rendering
description: "Configurer le rendu temps réel Three.js pour photoréalisme et qualité adaptative sur navigateur."
---

# Web Rendering

## Activation et mission
Configurer le rendu temps réel Three.js pour photoréalisme et qualité adaptative sur navigateur. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
profil GPU/navigateur, calibration, GLB, style, limites. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
renderer, PBR, HDRI, réglages, captures et profil. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Démarrer WebGL2 baseline et valider cube 1 m, axes et couleurs.
2. Charger GLB et matériaux avec color spaces corrects, HDRI licenciée et exposition calibrée.
3. Configurer ombres et lumière, détails et AO selon budget, éviter bloom excessif.
4. Instancier objets répétés, LOD, culling, adaptive DPR.
5. Tester WebGPU séparément si disponible, comparer images et fallback.
6. Capturer quatre vues réelles et profil FPS/mémoire.

## Critères d’acceptation et tests
Calibration, rendu réel, ressources libérées, cible performance mesurée avec profil. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Si WebGPU incompatible revenir baseline, réduire shadows/DPR, ne pas qualifier le rendu photoréaliste sans revue. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Rendre une place et un café sous lumière naturelle.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/03-visual-experience.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [materials-pbr](../materials-pbr/SKILL.md), [lighting](../lighting/SKILL.md), [performance-optimization](../performance-optimization/SKILL.md).
