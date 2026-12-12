---
name: ai-cost-accounting
description: "Contrôler et suivre précisément réservations, usages, estimations, coûts facturés et budgets multi-niveaux."
---

# Comptabilité IA

## Activation et mission
Contrôler et suivre précisément réservations, usages, estimations, coûts facturés et budgets multi-niveaux.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
autorisation, tarifs datés et unités, run/game/task, usage brut expurgé, ID fournisseur, devise, budget et réservations.

## Livrables attendus
ledger auditable, alertes, coût par tâche/modèle/jeu, rapprochement et incertitudes.

## Procédure opérationnelle
1. Créer tarifs versionnés à partir de la documentation officielle ; conserver URL, date, SKU, tier, limites, devise et durée de validité. Rejeter tarif manquant ou périmé selon politique ; ne pas utiliser les valeurs de démonstration.
2. Calculer une borne haute disjointe pour entrée, cache, sortie, outils, images/audio et éventuels frais ; réserver atomiquement sur run/projet/période/tâche. Tester la concurrence. Aucun service payant autre que modèle autorisé.
3. Sur retour, stocker usage brut et mapper buckets selon provider/version. Ne pas additionner des sous-ensembles déjà comptés. Calculer Decimal, sans arrondir chaque token ; garder précision et arrondir seulement affichage/facture selon règle.
4. Settlement idempotent par ID requête ; un retry est une nouvelle dépense potentielle. Timeout = réservation ouverte, usage inconnu ; ne pas créditer sans preuve. Enregistrer toute dépense au-delà de la borne et suspendre les nouveaux appels.
5. Agréger coût calculé, réservé, coût facturé, inconnus, disponible, devise. Alerter 50/80/95 %, bloquer à limite ; ne pas assimiler coût estimé au montant facturé. Taxes et conversion datée séparées.
6. Rapprocher exports de facture par compte, modèle, date et requête ; documenter écarts et lignes non attribuées. Pour abonnement fixe, rapporter forfait, allocation analytique facultative et marginal inconnu si non observable.

## Critères d’acceptation et tests
Deux appels concurrents ne dépassent pas la somme autorisée ; doublon de settlement n'ajoute pas de coût ; usage absent bloque ; fixtures de chaque provider vérifient cache/reasoning ; pas de clés en base.

## Échecs et stratégies de récupération
Provider sans usage → strict refuse ou garde réservé ; nouvelle tarification → suspendre et réviser ; coût inattendu → enregistrer, bloquer, alerter.

## Exemple de mission
Une requête normalisée en buckets entrée non cache, entrée cache, sortie : multiplier chaque quantité par son taux versionné, puis comparer à réservation. Les taux exemples du kit sont fictifs.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [budget](../../../contracts/budget.md)
- [reporting](../../../contracts/reporting.md)

Compétences connexes : [model-routing](../model-routing/SKILL.md), [progress-reporting](../progress-reporting/SKILL.md), [production-cost-optimization](../production-cost-optimization/SKILL.md).

- [examples/usage.example.json](../../../examples/usage.example.json)
- [examples/rates.synthetic.json](../../../examples/rates.synthetic.json)
- [tools/studio_core.py](../../../tools/studio_core.py)
- [tests/test_studio_core.py](../../../tests/test_studio_core.py)
