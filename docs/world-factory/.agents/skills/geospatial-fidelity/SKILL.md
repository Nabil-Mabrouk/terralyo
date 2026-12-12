---
name: geospatial-fidelity
description: "Mesurer séparément la fidélité aux sources et le photoréalisme de la reconstruction."
---

# Geospatial Fidelity

## Activation et mission
Mesurer séparément la fidélité aux sources et le photoréalisme de la reconstruction. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
sources, provenance par champ, scene, preuves. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
rapport couverture, erreurs géométriques, labels, attribution. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Classifier observed/derived/estimated/fictional/unknown par champ.
2. Comparer footprints, heights, alignement routes et repère à source versionnée.
3. Fixer tolérances selon résolution et couverture, pas chiffre arbitraire.
4. Calculer couverture de mesures et distinguer estimation.
5. Émettre défauts locaux, préserver mesures fiables lors correction esthétique.
6. Afficher labels et licence dans inspecteur et export.

## Critères d’acceptation et tests
Aucune estimation présentée observée, rapport mesure/estimation séparé, sources et date. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Donnée contradictoire : documenter priorité et incertitude, ne pas certifier précision. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Façade synthétique sur footprint mesuré.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/04-geospatial.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [real-world-reconstruction](../real-world-reconstruction/SKILL.md), [visual-quality-assessment](../visual-quality-assessment/SKILL.md).
