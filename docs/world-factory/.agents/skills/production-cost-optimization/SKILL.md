---
name: production-cost-optimization
description: "Mesurer coût réel de production et modifications, maximiser capitalisation, arbitrer qualité/temps/IA."
---

# Optimisation économique

## Activation et mission
Mesurer coût réel de production et modifications, maximiser capitalisation, arbitrer qualité/temps/IA.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
compteurs réutilisation, temps tâches, dépenses ledger, cache hits, QA et objectifs.

## Livrables attendus
tableau de bord, coût par exigence et jeu, recommandations et benchmark comparable.

## Procédure opérationnelle
1. Compter exigences résolues et classes exact/variant/generator/import/new, actifs uniques vs instances ; calculer reuse rate et stockage évité avec dénominateurs explicites.
2. Mesurer wall time, compute, coûts IA par tâche et modèle, retries et inconnus ; distinguer local API 0 et énergie/temps estimés. Comparer coût calculé vs facturé.
3. Bench modification locale vs full rebuild sur même base/hardware, mesurer tâches invalidées, cache hits, temps, qualité et non-régression. Ne pas inventer pourcentages d'économie.
4. Prioriser goulots récurrents : générateur, meilleure indexation, script deterministic, contexte réduit, modèle local ou modèle externe plus efficace si autorisé. Évaluer coût total, pas prix token seul.
5. Fixer objectifs par milestone, tracer hypothèses et mesures ; mettre en backlog amélioration skills, pas réduire qualité obligatoire ni droits pour économie.

## Critères d’acceptation et tests
KPI reproductibles, inconnus affichés, comparaison même scope, aucun coût payant non autorisé, recommandations fondées.

## Échecs et stratégies de récupération
Taux reuse gonflé par instances → corriger dénominateur ; mesure temps non comparable → rerun ; coût manquant → réconcilier.

## Exemple de mission
Modification audio 2 jobs sur 40, temps mesuré vs rebuild complet ; constater gain seulement après test.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [budget](../../../contracts/budget.md)
- [quality](../../../contracts/quality.md)
- [reporting](../../../contracts/reporting.md)

