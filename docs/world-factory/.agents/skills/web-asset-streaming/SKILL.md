---
name: web-asset-streaming
description: "Livrer GLB, textures et audio par hash avec cache, priorité et contrôle mémoire."
---

# Web Asset Streaming

## Activation et mission
Livrer GLB, textures et audio par hash avec cache, priorité et contrôle mémoire. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
asset manifests, hashes, ACL, poids, LOD. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
loader, cache refcount, metrics, access routes. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Valider manifests et URI, aucun external fetch depuis GLB non autorisé.
2. Servir blobs via ACL/range, cache privé/public selon droits.
3. Prioriser nearby/hero et placeholders clairement marqués, limiter concurrence.
4. Précharger avant swap, annuler demandes stale et fallback LOD.
5. Dispose resources non référencées, mesurer tailles et mémoire.
6. Compresser Meshopt/KTX2 seulement après validation compat.

## Critères d’acceptation et tests
Aucun téléchargement de blob privé via hash seul, perf mesurée, failed load visible. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Erreur blob garder mesh précédent et retry borné ; réduire LOD sur GPU faible. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Charger uniquement nouveau matériau du café.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/02-architecture.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [asset-deduplication](../asset-deduplication/SKILL.md), [web-scene-runtime](../web-scene-runtime/SKILL.md), [multi-tenant-isolation](../multi-tenant-isolation/SKILL.md).
