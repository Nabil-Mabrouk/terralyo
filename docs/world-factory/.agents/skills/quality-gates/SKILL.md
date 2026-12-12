---
name: quality-gates
description: "Agréger preuves, verdicts et gates pour décider passage, publication, livraison partielle ou blocage."
---

# Pilotage qualité et recette

## Activation et mission
Agréger preuves, verdicts et gates pour décider passage, publication, livraison partielle ou blocage.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
brief, critères par phase, preuves tests, logs, captures, profil, licences et ledger.

## Livrables attendus
matrice exigences→tests→preuves, décisions G0–G6, défauts et recette finale.

## Procédure opérationnelle
1. Construire matrice dès plan ; chaque exigence obligatoire possède seuil/test, responsable et preuve ; marquer cas conditionnels (manette physique, OS cible, GPU).
2. À chaque gate, vérifier preuves fraîches de la révision, statuts pass/fail/not_run/waived, distinguer test automatique et humain ; pas de moyenne qui masque un défaut bloquant.
3. Contrôler architecture A–I de contracts/quality.md, droits et coûts ; vérifier non-impact hashes, réutilisation et builds indépendants. Classer défauts critiques/majeurs/mineurs par impact.
4. En cas d'échec, ouvrir tâche ciblée et retour gate, limite de réparations ; conserver dernière révision validée. Dérogation explicite ne change pas test échoué en pass.
5. Compiler rapport final avec commandes reproductibles, matériel, dates, artefacts, mesures, coûts calculés/facturés et inconnus, limites et décisions autonomes.

## Critères d’acceptation et tests
Toute exigence obligatoire pass avant DONE, preuves correspondantes, aucune erreur masquée ; partial ou blocked correctement affichés.

## Échecs et stratégies de récupération
Pas de GPU → rendu not_run ; absence de preuves → gate bloque ; scope modifié → plan et critères versionnés.

## Exemple de mission
Gate G5 échoue 1% low, réduire ombres ciblées, reprofiler puis réexécuter smoke avant export.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [quality](../../../contracts/quality.md)
- [production](../../../contracts/production.md)
- [reporting](../../../contracts/reporting.md)

- [examples/qa-report.example.json](../../../examples/qa-report.example.json)
