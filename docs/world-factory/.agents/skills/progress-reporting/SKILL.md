---
name: progress-reporting
description: "Donner des retours réguliers et vérifiables pendant les productions longues, suivre coûts, jalons, previews et blocages."
---

# Reporting et supervision

## Activation et mission
Donner des retours réguliers et vérifiables pendant les productions longues, suivre coûts, jalons, previews et blocages.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
DAG, événements, logs des workers, métriques, preuves, état ledger et cadence configurée.

## Livrables attendus
journal durable, vue utilisateur, heartbeat et résumés, checkpoints et bilan.

## Procédure opérationnelle
1. Lancer un superviseur séparé du worker. Émettre démarrage et plan immédiatement ; heartbeat 30 s, synthèse maximum 120 s pendant run actif et jalons instantanés. Diffuser depuis journal, pas depuis une promesse du LLM.
2. Calculer avancement par poids des tâches acceptées, conserver dénominateur/version plan ; si inconnu, afficher phase/compteurs. Un processus actif mais silencieux n'est pas une tâche réussie ; ETA seulement si observations suffisantes.
3. Rapporter tâches, artefacts nouveaux/réutilisés, tests, erreurs, coût reconnu/réservé/facturé/inconnu, prochain objectif et preview accessible. Générer texte via templates sans consommer tokens externes.
4. Capturer sortie et code retour expurgés ; détecter silence, vérifier processus puis timeout, contrôler annulation. Publier événement de blocage en cas de perte de signal, jamais inventer un pourcentage.
5. À reconnexion, replay par séquence, dédupliquer et fournir snapshot actuel ; après pause/reprise, garder les mêmes IDs et réservations. Permettre de consulter dernier build pendant staging.
6. En final, lister résultats réels, coûts, tâches ouvertes, tests, défauts, chemins, politique de révision ; indiquer limites si client sans streaming. Ne pas demander une réponse à chaque jalon.

## Critères d’acceptation et tests
Test simulé d'un worker silencieux 3 min : heartbeats observables et synthèse à intervalle ; événements monotones ; échec et budget bloqué visibles ; reprise ne double pas les événements métiers.

## Échecs et stratégies de récupération
Client déconnecté → journal + polling ; outil ne fournit pas progression → statut indéterminé ; preuve absente → non testé.

## Exemple de mission
« Assemblage : 12/24 tâches validées, 48 % pondéré, 31 actifs réutilisés, 0,42 $ calculé, 0,10 $ réservé ; façade B007 en cours. » Exemple fictif.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [reporting](../../../contracts/reporting.md)
- [budget](../../../contracts/budget.md)

Compétences connexes : [orchestration](../orchestration/SKILL.md), [rollback-recovery](../rollback-recovery/SKILL.md), [ai-cost-accounting](../ai-cost-accounting/SKILL.md).

- [examples/event.example.json](../../../examples/event.example.json)
- [tools/studio_core.py](../../../tools/studio_core.py)
