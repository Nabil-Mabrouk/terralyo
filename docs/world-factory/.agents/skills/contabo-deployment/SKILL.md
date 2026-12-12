---
name: contabo-deployment
description: "Déployer et maintenir le studio sur VPS Contabo sans achat annexe ni GPU obligatoire."
---

# Contabo Deployment

## Activation et mission
Déployer et maintenir le studio sur VPS Contabo sans achat annexe ni GPU obligatoire. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
profil VPS, domaine, autorisation, secrets, builds. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
compose, nginx, TLS, backups, smoke, runbook. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Préflight ressources et accès, définir quotas et versions verrouillées.
2. Configurer services privés et reverse proxy TLS, secrets hors git, non-root.
3. Lancer staging migrations et health, vérifier SSE buffering et ACL blobs.
4. Tester backup DB+CAS restore, smoke fonctionnel et budget zéro.
5. Déployer seulement après autorisation, rollback release et migration plan.
6. Surveiller CPU/RAM/disque/queue, worker local sortant.

## Critères d’acceptation et tests
Compose config et builds vérifiés, TLS/health/smoke réels, restore testé, pas ports DB publics. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
VPS trop petit réduire AOI/concurrence ; sans accès livrer runbook et not_run. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Staging 1 worker CPU et navigateur client.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/07-deployment-contabo.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [platform-observability](../platform-observability/SKILL.md), [multi-tenant-isolation](../multi-tenant-isolation/SKILL.md), [distributed-workers](../distributed-workers/SKILL.md).
