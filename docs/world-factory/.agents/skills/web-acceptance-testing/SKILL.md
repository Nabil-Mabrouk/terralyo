---
name: web-acceptance-testing
description: "Vérifier la plateforme de bout en bout avec navigateur, fixtures, qualité et mesures réelles."
---

# Web Acceptance Testing

## Activation et mission
Vérifier la plateforme de bout en bout avec navigateur, fixtures, qualité et mesures réelles. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
AT matrix, build, fixtures, hardware, evidence. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
pytest/Playwright tests, screenshots, QA report. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Épingler fixture seed et version, démarrer API et browser.
2. distinguer mock de réel.
3. Tester événements, live/replay, edit, jeu et budget zéro.
4. Capturer screenshot réel avec caméra/renderer et preuves.
5. Tester isolation, fail/recovery, perf et accessibilité.
6. Tester manette réelle si disponible, sinon noter non exécuté.
7. Rapporter pass/fail/blocked/not_run et limiter corrections.

## Critères d’acceptation et tests
AT-01 à AT-16 avec preuves, pas de green artificiel, perf réelle nommée. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Si environnement headless non graphique, tests structurels seuls et QA visuelle blocked. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
M1 live build puis M4 joystick smoke.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/09-roadmap-acceptance.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [quality-gates](../quality-gates/SKILL.md), [automated-playtesting](../automated-playtesting/SKILL.md), [visual-quality-assessment](../visual-quality-assessment/SKILL.md).
