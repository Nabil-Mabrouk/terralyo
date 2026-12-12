---
name: web-platform-architecture
description: "Construire une plateforme web modulaire, observable et incrémentale, du navigateur aux workers."
---

# Web Platform Architecture

## Activation et mission
Construire une plateforme web modulaire, observable et incrémentale, du navigateur aux workers. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
profil VPS, brief, contrats, repo existant. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
ADR, modules API/web/worker, interfaces, tranche verticale. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Lire ADR web-first et vérifier versions.
2. Définir frontières de modules, dépendances et transactions, séparer runtime et développement.
3. Créer monolithe FastAPI et frontend React/TS, santé et migrations.
4. Implémenter source canonique Postgres, API REST et journal durable avant ajout de broker.
5. Démontrer fixture réelle du viewport à la révision, puis étendre selon roadmap.

## Critères d’acceptation et tests
Build et health réels, responsabilités séparées, aucun service non implémenté annoncé actif. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Si infrastructure indisponible utiliser tests locaux et marquer intégration bloquée, pas mock présenté comme prod. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Lancer M0 puis M1 sans LLM payant.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/02-architecture.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [orchestration](../orchestration/SKILL.md), [project-bootstrap](../project-bootstrap/SKILL.md), [event-streaming](../event-streaming/SKILL.md).
