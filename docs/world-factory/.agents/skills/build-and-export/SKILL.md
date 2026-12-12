---
name: build-and-export
description: "Construire un exécutable indépendant du studio, verrouiller versions, packager licences et vérifier lancement."
---

# Build et export autonome

## Activation et mission
Construire un exécutable indépendant du studio, verrouiller versions, packager licences et vérifier lancement.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
révision validée, moteur et export templates, lockfile, plateformes, presets, tests.

## Livrables attendus
build immuable, checksums, manifest, crédits, instructions et rapport smoke.

## Procédure opérationnelle
1. Vérifier gate G0–G5, versions moteur/plugins, export templates gratuits installés, dépendances exactes, chemins res:// et ressources runtime. Aucun secret/provider key dans export.
2. Matérialiser assets transitifs, exporter depuis staging avec preset explicite et commande version adaptée ; utiliser logs et code retour, gérer chemins espaces. Ne pas overwriter build publié.
3. Inclure notices/licences et attribution, config utilisateur, saves versionnées, contrôles et limitations ; vérifier taille, hashes et manifeste build.
4. Tester lancement depuis dossier isolé sans bibliothèque source/IA/réseau si offline, parcours et interactions, contrôleur logique et export plateforme réelle si dispo.
5. Publier sous game/revision/platform, conserver ancien build, signer/checksum selon moyens gratuits ; rapporter non testé (OS absent) et ne pas annoncer compatibilité universelle.

## Critères d’acceptation et tests
Exécutable démarre hors studio, aucun missing asset, smoke pass, crédits et contrôles accessibles, hash valide, coût et QA joints.

## Échecs et stratégies de récupération
Templates export absents → blocked ; chemin absolu → packager res:// ; build ne démarre pas → conserver précédent et corriger.

## Exemple de mission
Godot --headless --path <project> --export-release <preset> <path> ; vérifier syntaxe version et exécuter rendu réel ensuite.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

Compétences connexes : [quality-gates](../quality-gates/SKILL.md), [licence-compliance](../licence-compliance/SKILL.md), [regression-testing](../regression-testing/SKILL.md).


## Adaptation web V2
Pour le runtime principal, transposer les étapes moteur vers Three.js/Rapier et manifests glTF ; Godot uniquement pour export natif. Lire [architecture V2](../../../docs/02-architecture.md) et [protocole de scène](../../../docs/06-data-and-api.md). Respecter identifiants stables, patch atomique et work/stable heads ; ne pas imposer de build Godot pour valider un monde web.
