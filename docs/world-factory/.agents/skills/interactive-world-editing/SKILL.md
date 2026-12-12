---
name: interactive-world-editing
description: "Transformer une sélection et un prompt court en patch contrôlé, réversible et local."
---

# Interactive World Editing

## Activation et mission
Transformer une sélection et un prompt court en patch contrôlé, réversible et local. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
selection entity/component/base, screenshot, prompt, scope, budget. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
dry run impact, edit run, preview diff, commit. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Raycast ID stable et inspecter editable fields, capturer contexte minimal.
2. Interpréter intention en typed patch, default instance scope.
3. Calculer impact old/new, coût et conflits, demander précision seulement si critique.
4. Appliquer staging clone-on-write, QA et compare.
5. Commit CAS ou rollback, préserver stable et runtime.
6. Rapporter coût et hashes inchangés, permettre undo.

## Critères d’acceptation et tests
Modification audio sans Blender, matériau sans nav, stale base 409, other world intact. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Entité ambiguë : demander sélection ; fail QA garder stable et expliquer. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Rends cette façade plus ancienne.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/01-product-spec.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [entity-selection](../entity-selection/SKILL.md), [dependency-analysis](../dependency-analysis/SKILL.md), [scene-patching](../scene-patching/SKILL.md).
