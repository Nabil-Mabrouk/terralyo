---
name: skill-improvement
description: "Capitaliser incidents, méthodes, tests et générateurs, proposer modifications skills versionnées sans auto-dérive."
---

# Amélioration des compétences

## Activation et mission
Capitaliser incidents, méthodes, tests et générateurs, proposer modifications skills versionnées sans auto-dérive.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
run reports, défauts récurrents, coûts, tests, skills utilisées, changements de toolchain.

## Livrables attendus
postmortem, proposition patch skill/générateur, cas de régression et métrique.

## Procédure opérationnelle
1. Classer échecs par cause (connaissance, outil, données, contrat, budget), mesurer fréquence/coût ; distinguer symptôme et cause. Chercher doublons de guidance.
2. Transformer leçons en règles précises, scripts ou templates testables ; ajouter exemple positif/négatif et preuve. Préférer contrôle déterministe à phrase vague.
3. Versionner changement de skill et générateur, exécuter tests de référence et vérifier rétrocompatibilité. Comparer coût contexte et effet sur taux échec ; pas d'inflation inutile de SKILL.md.
4. Faire revue/promotion explicite selon gouvernance, journaliser auteur/raison/version, rollback possible ; les agents n'écrasent pas politique budget/sécurité ni modifient droits.
5. Mettre index et cross-references, notifier changements utiles ; ne pas relancer tous jeux pour mise à jour documentaire. Tester sur mission suivante.

## Critères d’acceptation et tests
Chaque amélioration a incident/preuve et test, pas de règle contradictoire, budget/sécurité intacts, ancienne version restaurable.

## Échecs et stratégies de récupération
Skill devient trop long → déplacer détail dans references ; test régression fail → ne pas promouvoir ; connaissance incertaine → hypothèse marquée.

## Exemple de mission
Balcons flottants récurrents → contrainte supports/sockets + test mesh, nouvelle version générateur, pas seulement instruction « fais mieux ».

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)
- [budget](../../../contracts/budget.md)

