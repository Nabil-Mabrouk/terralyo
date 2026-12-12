---
name: agent-visualization
description: "Associer le travail réel des agents aux zones et objets visibles du monde."
---

# Agent Visualization

## Activation et mission
Associer le travail réel des agents aux zones et objets visibles du monde. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
task events, role, entity IDs, AABB, status. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
agent overlay, panel, follow mode. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Associer chaque task à scope spatial ou non spatial déclaré.
2. Afficher label, role, statut, coût, evidence et last heartbeat.
3. Distinguer activité orchestrateur et worker, pas de fausse animation.
4. Cliquer tâche/agent sélectionne AABB, follow caméra optionnel.
5. Coalescer rafales et nettoyer overlays terminés, respecter accessibilité.

## Critères d’acceptation et tests
Un event task réel déclenche overlay correct, non spatial sans localisation fictive. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Tâche sans cible : panel texte ; lease expiré signaler worker perdu. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Suivre agent toiture du bâtiment B007.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/03-visual-experience.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [progress-reporting](../progress-reporting/SKILL.md), [cinematic-camera](../cinematic-camera/SKILL.md).
