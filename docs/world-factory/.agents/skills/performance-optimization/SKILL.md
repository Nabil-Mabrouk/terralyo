---
name: performance-optimization
description: "Maintenir fluidité et mémoire sur hardware cible, mesurer avant/après et prioriser corrections localisées."
---

# Optimisation et profilage

## Activation et mission
Maintenir fluidité et mémoire sur hardware cible, mesurer avant/après et prioriser corrections localisées.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
build, hardware réel, scène/parcours fixe, objectifs fps, mémoire, profil CPU/GPU, assets.

## Livrables attendus
profil reproductible, budget par catégorie, patches ciblés et comparaison qualité.

## Procédure opérationnelle
1. Fixer renderer, résolution, qualité, driver, parcours, échauffement, trois passages ; mesurer frame time p50/p95/p99, FPS, 1% low (méthode fixée), RAM/VRAM, draw calls, chargement.
2. Identifier goulot CPU/GPU/mémoire ; localiser scene/chunk/material et pics. Ne pas optimiser à l'aveugle ou utiliser headless pour FPS graphique.
3. Appliquer instancing/MultiMesh pour statiques, LOD/HLOD, visibility ranges, occlusion selon moteur, atlases/compression/mips, culling lights/particles et pooling. Conserver interactions et silhouettes.
4. Prioriser changements réversibles ; budgets par zone et distance. Réduire résolution/effets uniquement si annoncé ; préserver captures comparables et qualité acceptée.
5. Reprofiler même parcours et comparer, vérifier collisions, nav, transitions, scènes non touchées ; stocker presets low/medium/high et rapport.

## Critères d’acceptation et tests
Cible mesurée atteinte ou écart explicite, pas de dégradation silencieuse, métriques avant/après sur même machine, tests pass.

## Échecs et stratégies de récupération
VRAM saturée → texture/streaming ; CPU draw calls → batch ; GPU shadows → limiter lumières ; cible irréaliste → proposer réglage ou scope réduit.

## Exemple de mission
Sur GPU 6 Go, réduire textures lointaines à 1K et instancier plantes, conserver gros plans des intérieurs.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [quality](../../../contracts/quality.md)
- [production](../../../contracts/production.md)

