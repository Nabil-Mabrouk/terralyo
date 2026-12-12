---
name: web-scene-runtime
description: "Appliquer des révisions de scène Three.js par ID stable sans rechargement complet."
---

# Web Scene Runtime

## Activation et mission
Appliquer des révisions de scène Three.js par ID stable sans rechargement complet. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
snapshot, events, asset refs, transforms. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
store normalisé, pool assets, swap atomique, tests reducer. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Initialiser store via snapshot et watermark cohérents.
2. Vérifier world/branch, séquence, base et operations avant mutation.
3. Précharger nouveaux blobs puis remplacer à frame boundary, garder caméra et objets non touchés.
4. Comptabiliser refs de geometry/material/texture, disposer seulement quand plus utilisé.
5. Séparer canonical revision, rendered revision et stable gameplay.
6. Annuler chargements obsolètes, resync après gap et signaler erreurs.

## Critères d’acceptation et tests
Patch local laisse hashes/handles non affectés, duplicate ignoré, gap resync, 20 patches sans fuite non bornée. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Échec GLB conserve ancien mesh et erreur visible, snapshot reload après retry borné. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Remplacer seulement la façade B007.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/06-data-and-api.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [scene-delta-protocol](../scene-delta-protocol/SKILL.md), [web-asset-streaming](../web-asset-streaming/SKILL.md), [entity-registry](../entity-registry/SKILL.md).
