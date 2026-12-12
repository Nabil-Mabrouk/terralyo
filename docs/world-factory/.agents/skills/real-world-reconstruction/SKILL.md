---
name: real-world-reconstruction
description: "Transformer emprises, relief et routes observés en scène jouable enrichie et traçable."
---

# Real World Reconstruction

## Activation et mission
Transformer emprises, relief et routes observés en scène jouable enrichie et traçable. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
AOI, features, CRS, hauteur/DEM, style. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
terrain, greybox, bâtiments, routes, provenance. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Projeter vers origine locale X=E Y=alt Z=-N, tester repère.
2. Assembler terrain et routes avec seams, pentes et ponts/tunnels.
3. Extruder footprints et hauteurs mesurées, estimer explicitement manque.
4. Générer toits et façades plausibles par assets réutilisés, conserver géométrie observée.
5. Créer collisions et accès fictifs clairement identifiés.
6. Comparer dimensions source et visualiser provenance.

## Critères d’acceptation et tests
Test aller-retour CRS, emprises, hauteur, parcours, date et classifications visibles. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Manque DEM -> plat estimé, pas façade photo inventée, ne pas changer de mode silencieusement. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Reconstruire 100m de quartier français.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/04-geospatial.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [geospatial-fidelity](../geospatial-fidelity/SKILL.md), [urban-planning](../urban-planning/SKILL.md), [terrain-generation](../terrain-generation/SKILL.md).
