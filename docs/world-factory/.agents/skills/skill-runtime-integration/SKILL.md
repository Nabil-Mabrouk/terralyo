---
name: skill-runtime-integration
description: "Transformer une compétence documentaire en capacité exécutable versionnée et contrôlée."
---

# Skill Runtime Integration

## Activation et mission
Transformer une compétence documentaire en capacité exécutable versionnée et contrôlée. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
SKILL.md, manifest, handler, schemas, capabilities. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
registry, typed adapter, cache/retry policy, tests. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Découvrir index et charger seulement documentation utile.
2. Valider manifest version inputs outputs worker, limites et événements.
3. Implémenter handler approuvé avec outils structurés sans shell libre.
4. Marquer documented/implemented/validated/disabled.
5. activer uniquement après tests.
6. Enregistrer cache key, seeds, preuves, coût et provenance.
7. Évaluer régression skill avant upgrade et pin version par run.

## Critères d’acceptation et tests
Skill absent/disabled refusé, schema invalid input refusé, handler test réel, no arbitrary execution. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Si pas de handler bloquer tâche et proposer alternative, jamais inventer output. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Activer générateur greybox après test fixture.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/05-production-runtime.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [toolchain-integration](../toolchain-integration/SKILL.md), [skill-improvement](../skill-improvement/SKILL.md), [orchestration](../orchestration/SKILL.md).
