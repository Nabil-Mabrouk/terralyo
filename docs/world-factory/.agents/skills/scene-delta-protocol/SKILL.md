---
name: scene-delta-protocol
description: "Définir les patches atomiques et réducteurs déterministes entre le monde canonique et le navigateur."
---

# Scene Delta Protocol

## Activation et mission
Définir les patches atomiques et réducteurs déterministes entre le monde canonique et le navigateur. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
snapshot, patch, base, schemas, asset refs. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
event revision.committed, reducer TS/Python, tests fixtures. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Valider schéma, IDs, ordre, type et base.
2. résoudre asset refs autorisées.
3. Appliquer liste operations sur copie et valider parent graph et champs.
4. Commit révision + event atomiques, stable head séparé.
5. Ignore duplicate, gap/base mismatch -> resync, cursor avance après validation.
6. Map V1 underscore events au namespace V2 une seule fois.
7. Générer types depuis schemas et tester fixture shared cross-lang.

## Critères d’acceptation et tests
Snapshot+replay donne même état, atomicité échec, unchanged identities, stable séparée. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Patch inconnu ou version incompatible : refuser et reload snapshot, jamais appliquer partiellement. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Modifier matériau puis audio sans géométrie.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/06-data-and-api.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [scene-patching](../scene-patching/SKILL.md), [web-scene-runtime](../web-scene-runtime/SKILL.md), [event-streaming](../event-streaming/SKILL.md).
