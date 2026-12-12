---
name: multi-tenant-isolation
description: "Isoler mondes, assets, coûts, événements et workers par tenant avec droits explicites."
---

# Multi Tenant Isolation

## Activation et mission
Isoler mondes, assets, coûts, événements et workers par tenant avec droits explicites. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
auth, role, resource refs, policy. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
ACL, guards, security tests, audit. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Définir tenant ownership et rôles, session Secure/HttpOnly et CSRF.
2. Résoudre IDs via tenant scope dans toutes routes, SSE et blob refs.
3. Séparer CAS physique et ACL logique, pas hash comme autorisation.
4. Worker claims limités par tâche et scope, clés rotatives.
5. Tester deux tenants, IDOR, fork, export, logs, revocation.
6. Quotas et GC sans suppression de blob référencé ailleurs.

## Critères d’acceptation et tests
Tests cross-tenant fail closed, API keys absentes frontend, public partage opt-in. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Droit ambigu -> 403 sans révéler existence ; incident révoquer token et auditer. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Tenant B tente GET hash et events de A.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/08-security-and-cost.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [security-sandbox](../security-sandbox/SKILL.md), [licence-compliance](../licence-compliance/SKILL.md), [web-asset-streaming](../web-asset-streaming/SKILL.md).
