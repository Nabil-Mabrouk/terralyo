---
name: incremental-build
description: "Exécuter uniquement tâches invalidées, cache par contenu, staging et checkpoints reproductibles."
---

# Reconstruction incrémentale

## Activation et mission
Exécuter uniquement tâches invalidées, cache par contenu, staging et checkpoints reproductibles.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
DAG tâches, impact set, inputs et hashes, tool versions, cache, budget.

## Livrables attendus
outputs dérivés, rapports hits/misses, métriques et staging validé.

## Procédure opérationnelle
1. Définir clés de cache canonique incluant code/générateur, paramètres, seed, versions outils/plugins, dépendances et environnement déterminant ; outputs manifest avec hashes.
2. Trier DAG et planifier jobs invalidés, vérifier cache hit par hash et existence ; réutiliser outputs valides, ne pas réexécuter appel IA historique. Limiter GPU concurrence et sorties disjointes.
3. Exécuter en staging avec timeout/logs/heartbeat et checkpoint ; sandbox chemins. Écrire atomiquement, valider chaque output avant marquer tâche réussie ; cache seulement artefact validé.
4. Construire seulement scènes/chunks concernés, éventuellement repackage build complet sans générer assets. Rebake global si nécessité mesurée, journaliser raison.
5. Comparer hashes non impactés, exécuter tests ciblés et smoke global ; commit CAS révision base, si conflit replan. Mesurer temps vs baseline full build réel.

## Critères d’acceptation et tests
Audio patch ne lance aucun job mesh ; cache invalidé si version change ; arrêt/reprise conserve tâches validées ; build final cohérent.

## Échecs et stratégies de récupération
Output hash mauvais → cache miss ; job écrit hors scope → rejeter ; import Godot réimporte plus que prévu → mesurer et optimiser, pas prétendre évité.

## Exemple de mission
Patch fenêtre : reconstruire façade et collision si ouverte, nav si passage, preview ; reste de ville réutilisé.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)
- [reporting](../../../contracts/reporting.md)

Compétences connexes : [dependency-analysis](../dependency-analysis/SKILL.md), [scene-patching](../scene-patching/SKILL.md), [progress-reporting](../progress-reporting/SKILL.md), [rollback-recovery](../rollback-recovery/SKILL.md).

- [tools/studio_core.py](../../../tools/studio_core.py)
- [examples/dependencies.example.json](../../../examples/dependencies.example.json)

## Adaptation web V2
Pour le runtime principal, transposer les étapes moteur vers Three.js/Rapier et manifests glTF ; Godot uniquement pour export natif. Lire [architecture V2](../../../docs/02-architecture.md) et [protocole de scène](../../../docs/06-data-and-api.md). Respecter identifiants stables, patch atomique et work/stable heads ; ne pas imposer de build Godot pour valider un monde web.
