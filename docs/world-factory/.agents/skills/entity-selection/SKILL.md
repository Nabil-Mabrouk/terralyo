---
name: entity-selection
description: "Permettre de pointer une entité à la manette et transmettre contexte exact à l'agent pour édition locale."
---

# Sélection et édition en jeu

## Activation et mission
Permettre de pointer une entité à la manette et transmettre contexte exact à l'agent pour édition locale.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
mode édition, rayon caméra, collider mapping, entity registry, screenshot et commande utilisateur.

## Livrables attendus
selection token (ID, revision, component, scope), contexte ciblé et preview patch.

## Procédure opérationnelle
1. Séparer mode joueur/édition avec activation explicite et HUD, raycast depuis caméra vers couches sélectionnables ; résoudre collider child vers entité stable, choisir parent/sous-composant.
2. Afficher nom, ID, catégorie, bounding box, asset version et scope par défaut instance ; permettre cyclage parent/enfants et sélection audio via zone/liste si invisible.
3. Capturer screenshot et caméra, entity record, editable params, voisins proches et révision, sans envoyer données inutiles. Ambiguïté → afficher options, pas choisir un bâtiment au hasard.
4. Transformer commande en patch plan ; montrer impact et autorisation si scope global/irreversible/budget. Garder état jeu et dernière révision validée pendant staging.
5. Après validation, recharger sous-scène si sûr ou appliquer au prochain reload, conserver sélection et état compatible ; afficher comparaison et undo.

## Critères d’acceptation et tests
Sélection pointe ID stable, patch ne change pas voisins hors impact, mode jeu n'écrit pas, cible stale détectée.

## Échecs et stratégies de récupération
Hit collider sans ID → resolver parent/group ; sélection obsolète → rebase ; édition runtime impossible → preview build séparé, ne pas prétendre hot reload.

## Exemple de mission
Pointer façade café et dire « plus réaliste » ; agent reçoit B007/facade, screenshot, version et overrides.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

