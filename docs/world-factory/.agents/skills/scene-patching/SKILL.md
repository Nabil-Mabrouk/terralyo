---
name: scene-patching
description: "Appliquer opérations structurées à révision canonique, contrôler préconditions, preview et commit ou rollback."
---

# Patches transactionnels

## Activation et mission
Appliquer opérations structurées à révision canonique, contrôler préconditions, preview et commit ou rollback.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
base revision, cible, scope, ops typées, préconditions, autorisation et impact.

## Livrables attendus
patch plan, staging revision, diff, tests, inverse/snapshot et commit.

## Procédure opérationnelle
1. Valider schéma des opérations add_entity, set_override, replace_asset, set_transform, set_component, delete_entity, publish_version ; whitelist champs, types et chemins, précondition valeur/hash.
2. Résoudre IDs et base, vérifier scope et lock de ressource ; calculer impact et budgets. Détecter conflits avec autres jobs ; rebase explicite, jamais last-write-wins silencieux.
3. Appliquer en copie staging, enregistrer anciennes valeurs et snapshots, vérifier refs, parents, contrats et états. Ne jamais modifier blobs publiés.
4. Build invalidé, preview comparée et tests ; si résultat non accepté, garder base, archiver diagnostic et annuler staging. Pour opérations globales/multi-jeux requérir autorisation.
5. Commit atomique logique via pointeur révision CAS après tests ; journal append-only, publier build/revisions immuables, exposer undo.

## Critères d’acceptation et tests
Patch fail laisse base intacte ; précondition stale refuse ; diff respecte scope ; rollback et reprise idempotents.

## Échecs et stratégies de récupération
Validation fail → discard staging et réparer ; dépendance inconnue → élargir impact ; race → relire base, ne pas écraser.

## Exemple de mission
set_override material.roughness de 0.3 à 0.7 avec precondition 0.3 sur B007/facade.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

Compétences connexes : [entity-selection](../entity-selection/SKILL.md), [dependency-analysis](../dependency-analysis/SKILL.md), [incremental-build](../incremental-build/SKILL.md), [regression-testing](../regression-testing/SKILL.md), [rollback-recovery](../rollback-recovery/SKILL.md).

- [examples/patch.example.json](../../../examples/patch.example.json)
- [contracts/patch.schema.json](../../../contracts/patch.schema.json)
