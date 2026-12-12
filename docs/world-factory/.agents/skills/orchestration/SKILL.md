---
name: orchestration
description: "Décomposer CREATE, MODIFY, IMPROVE, EXTEND ou BUILD en tâches autonomes, ordonnancer et superviser le travail."
---

# Pilotage des missions

## Activation et mission
Décomposer CREATE, MODIFY, IMPROVE, EXTEND ou BUILD en tâches autonomes, ordonnancer et superviser le travail.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
intention minimale, révision de base, budget, inventaire outils et machine, préférences déjà établies.

## Livrables attendus
plan DAG versionné, tâches et propriétaires, checkpoints, événements et bilan terminal.

## Procédure opérationnelle
1. Classer l'intention et résoudre la cible ; pour création établir le brief, pour modification figer le scope et la base. Déduire les choix réversibles, journaliser les hypothèses, ne demander que les décisions réellement bloquantes.
2. Vérifier dépendances/outils/version, droits, mode local/externe et budget. Faire un test de démarrage avant de promettre une capacité. Émettre plan avec jalons G0–G6 ou gates réduits pour patch.
3. Construire un DAG de tâches avec poids, hashes d'entrée, outputs, compétences, timeout, limites d'itération et propriétaire unique. Paralléliser seulement les écritures disjointes ; réserver GPU et coût avant les jobs.
4. Exécuter d'abord scripts déterministes, charger skills à la demande ; faire valider chaque résultat par tests, puis commit. Les agents proposent des patches structurés, jamais une écriture libre sur le jeu publié.
5. Sur échec, distinguer panne outil, défaut de contenu, conflit, budget et manque de capacité ; réparer dans la limite, fallback local ou scope réduit explicite. Replanifier avec événement et conserver preuves.
6. Rapporter résultat, artefacts, coût, réutilisation, tests, défauts ; terminer uniquement selon critères de qualité. En cas d'annulation, stopper nouvelles tâches et préserver révision validée.

## Critères d’acceptation et tests
DAG sans cycle de tâches, tous outputs ont un propriétaire et un test ; reprise depuis checkpoint ne republie pas une version déjà commitée ; état terminal concorde avec les preuves.

## Échecs et stratégies de récupération
Plan trop large → découper en vertical slice ; conflits d'écriture → relire base et recalculer patch ; tâche muette → superviseur, pas faux progrès.

## Exemple de mission
CREATE une ville méditerranéenne → brief, greybox, catalogue, bâtiments, assemblage, interactions, QA, build ; MODIFY porte 7 → cible, impact, patch, test local, commit.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [reporting](../../../contracts/reporting.md)
- [budget](../../../contracts/budget.md)

Compétences connexes : [progress-reporting](../progress-reporting/SKILL.md), [model-routing](../model-routing/SKILL.md), [ai-cost-accounting](../ai-cost-accounting/SKILL.md), [quality-gates](../quality-gates/SKILL.md).

- [examples/task.example.json](../../../examples/task.example.json)
- [config/studio.example.json](../../../config/studio.example.json)
