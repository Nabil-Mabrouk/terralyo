---
name: platform-observability
description: "Mesurer et rendre visibles l’avancement, les ressources, les erreurs, les coûts et les preuves."
---

# Platform Observability

## Activation et mission
Mesurer et rendre visibles l’avancement, les ressources, les erreurs, les coûts et les preuves. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
events, tasks, leases, metrics, ledger. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
health, logs expurgés, dashboards, alerts. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Logger structuré run/task/branch/revision, sans prompt/adresse/secrets.
2. Collecter CPU/RAM/disque/queue lag/lease, frame metrics et blob failures.
3. Supervisor heartbeat 30s et résumé <=120s depuis données, plan pondéré.
4. Afficher states et coût calculé/réservé/facturé/inconnu, alertes budget.
5. Health readiness/liveness et rétention logs, Prometheus/Grafana option auto-host.
6. Tester coupure worker, DB, disque, stream, redémarrage.

## Critères d’acceptation et tests
Heartbeat pendant tâche longue, alertes réelles, aucun taux arbitraire, reprise visible. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Logs silencieux -> vérifier lease/process, blocker explicite ; disque plein stopper écritures. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Suivre 30min de build sans LLM de reporting.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/07-deployment-contabo.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [progress-reporting](../progress-reporting/SKILL.md), [ai-cost-accounting](../ai-cost-accounting/SKILL.md), [event-streaming](../event-streaming/SKILL.md).
