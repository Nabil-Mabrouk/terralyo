---
name: project-bootstrap
description: "Créer un projet indépendant depuis un chassis versionné et vérifier outils, matériel, chemins, licences et isolation."
---

# Initialisation studio et jeu

## Activation et mission
Créer un projet indépendant depuis un chassis versionné et vérifier outils, matériel, chemins, licences et isolation.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
projet/jeu ID, template, système, machine, versions outils, mode de budget, chemin autorisé.

## Livrables attendus
arborescence, lock outils, config, manifest initial, scène minimale lancée et rapport préflight.

## Procédure opérationnelle
1. Inventorier versions stables réellement disponibles (Godot, Blender, Python, pilotes), disque libre, RAM/VRAM, contrôleur, accès GPU. Épingler versions et hash de templates, sans installer logiciel payant.
2. Créer dossier isolé et dépôt Git ; conserver code/manifests, exclure secrets, cache, gros blobs ; verrouiller dépendances, scripts de lancement et presets exports. Ne jamais écraser un dossier existant.
3. Générer monde vide canonique, entité spawn, caméra, sol, input map, scène test, rapport et registre local. Créer structure pour chunks, entities, overrides, lockfile, revisions et runs.
4. Valider conversion axes/échelle avec cube 1 m et axe avant, lancement graphique et headless si disponibles, détection manette, export minimal si templates installés.
5. Préparer sandbox staging et accès read-only bibliothèque ; définir cache local et quotas. Séparer assets partagés et ressources copiées/packagées dans build pour indépendance.

## Critères d’acceptation et tests
Lancement minimal documenté, versions exactes, pas de secrets versionnés, 2 jeux distincts peuvent coexister, aucun accès disque hors scope.

## Échecs et stratégies de récupération
GPU/outil absent → état blocked avec alternative gratuite ; version incompatible → adapter ou épingler, pas patch silencieux d'un autre jeu.

## Exemple de mission
Initialiser game-002 depuis chassis FPS ; le template a une version propre, les jeux existants gardent la leur.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

Compétences connexes : [toolchain-integration](../toolchain-integration/SKILL.md), [security-sandbox](../security-sandbox/SKILL.md), [build-and-export](../build-and-export/SKILL.md).


## Adaptation web V2
Pour le runtime principal, transposer les étapes moteur vers Three.js/Rapier et manifests glTF ; Godot uniquement pour export natif. Lire [architecture V2](../../../docs/02-architecture.md) et [protocole de scène](../../../docs/06-data-and-api.md). Respecter identifiants stables, patch atomique et work/stable heads ; ne pas imposer de build Godot pour valider un monde web.
