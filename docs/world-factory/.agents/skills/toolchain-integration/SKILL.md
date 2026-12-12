---
name: toolchain-integration
description: "Implémenter interfaces stables entre agents, Blender, Godot, Python, stockage et éventuel MCP, sans dépendance payante."
---

# Intégration et adaptateurs outils

## Activation et mission
Implémenter interfaces stables entre agents, Blender, Godot, Python, stockage et éventuel MCP, sans dépendance payante.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
versions outils, API cible, environnement OS, permissions et exigences.

## Livrables attendus
adaptateurs testés, CLI/JSON, logs, capabilities et fixtures.

## Procédure opérationnelle
1. Inventorier commandes et API réelles de la version installée ; tester disponibilité, version, chemins et exit code. MCP optionnel, vérifier projet et sécurité ; aucune promesse d'API inexistante.
2. Définir contrat d'appel structuré (request_id, action, inputs, cwd, timeout, outputs), validation schema, stdout/stderr séparés, erreurs typées ; pas d'exécution de texte arbitraire.
3. Blender background pour génération/inspection, Godot headless logique/import/export selon docs, graphique pour render. Scripts indépendants de sélection UI ; capturer machine et versions.
4. Connecter registry/CAS/cache/ledger et event journal, reservation GPU, sandbox et cancellation. Isoler adaptateur provider de logique studio ; clients agents configurés pour découvrir skills.
5. Ajouter tests contrat, mocks et test réel minimal ; gérer Windows paths/encoding et Linux, capabilities manquantes explicites. Épingler toolchain et migrer version via tests.

## Critères d’acceptation et tests
Test réel minimal par outil dispo, erreurs propagées, no paid dependency, paths sûrs, timeout/cancel et logs.

## Échecs et stratégies de récupération
MCP absent → CLI/Python ; API version différente → adapter ; aucun moteur/GPU → blocked, pas résultat fictif.

## Exemple de mission
subprocess Blender --background --python script.py -- args structurés, puis import Godot et validation GLB.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [Sécurité et sandbox](../security-sandbox/SKILL.md)


## Adaptation web V2
Pour le runtime principal, transposer les étapes moteur vers Three.js/Rapier et manifests glTF ; Godot uniquement pour export natif. Lire [architecture V2](../../../docs/02-architecture.md) et [protocole de scène](../../../docs/06-data-and-api.md). Respecter identifiants stables, patch atomique et work/stable heads ; ne pas imposer de build Godot pour valider un monde web.
