---
name: asset-quality-control
description: "Valider chaque actif selon catégorie avant admission dans la bibliothèque et assurer audit/revalidation."
---

# Qualification des actifs

## Activation et mission
Valider chaque actif selon catégorie avant admission dans la bibliothèque et assurer audit/revalidation.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
candidat et manifest, catégories, métriques, sources, droits et compatibilité moteur.

## Livrables attendus
verdict, tests et preuves, statut validated ou quarantine.

## Procédure opérationnelle
1. Appliquer profil catégorie : mesh (topologie/UV/import), texture (maps/échelle/colorspace), audio (loop/clipping/droits), prefab (interfaces/collision), comportement (contrat/tests), générateur (paramètres/seed).
2. Vérifier droits, provenance, dépendances et fichier de licence ; aucune licence présumée libre. Scanner scripts et archives, contrôler chemins et hashes.
3. Tester rendu/son réellement, référence et contexte de jeu ; mesurer métriques au lieu de déclarer qualité. Inclure limitations, LOD, compatibilité, exceptions validées.
4. Réparer en staging, retester défaut et régressions ; conserver ancien candidat et résultat. Publier uniquement après tous tests bloquants, avec versions des tests/outils.
5. En revalidation, marquer version déconseillée si défaut mais ne pas modifier/supprimer les jeux existants ; proposer migration.

## Critères d’acceptation et tests
Chaque gate a résultat et preuve, droits connus, aucun défaut bloquant, test consommateur minimal réussi.

## Échecs et stratégies de récupération
Test impossible faute GPU → partial/quarantine ; audio inaudible ou clip → corriger source ; modèle sans licence → bloque.

## Exemple de mission
Lampadaire testé jour/nuit, collider, socket ampoule, budget triangles et source CC0 vérifiée.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [quality](../../../contracts/quality.md)
- [production](../../../contracts/production.md)

