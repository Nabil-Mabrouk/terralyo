---
name: lighting
description: "Configurer soleil, ciel, exposition, ombres, éclairage intérieur et budgets adaptés au matériel."
---

# Éclairage et rendu

## Activation et mission
Configurer soleil, ciel, exposition, ombres, éclairage intérieur et budgets adaptés au matériel.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
style, latitude/heure si pertinente, HDRI libre, renderer, performance, zones.

## Livrables attendus
preset éclairage versionné, scènes/lights, bakes éventuels, captures et profil.

## Procédure opérationnelle
1. Choisir renderer Godot selon GPU et exigences, tester compatibilité ; définir lumière directionnelle, ciel/HDRI, ambiance, exposition et tonemapping. Ne pas promettre ray tracing temps réel.
2. Calibrer intensités et température, ombres cohérentes avec soleil, contact et lumière indirecte (baked ou dynamique selon coût). Vérifier transitions intérieurs/extérieurs.
3. Utiliser lights locales limitées, culling/distances et ombres seulement où utiles ; réflexion/probes selon renderer. Vérifier fuites, banding, acne et clipping hautes lumières.
4. Capturer vues fixes neutres et finales, vérifier matériaux, contraste lisible et confort joueur. Profiler GPU et VRAM à résolution cible ; réduire effets avant qualité structurante.
5. Stocker preset et bakes par chunk quand possible ; modification matériau/geometry évalue invalidation lumière/ombres/probes. Changement jour/nuit peut nécessiter rebake explicite.

## Critères d’acceptation et tests
Rendu graphique réel, aucune zone obligatoire illisible, ombres plausibles, profil mesuré et budget documenté.

## Échecs et stratégies de récupération
Trop sombre → exposition/indirect avant multiplier lumières ; GPU surcharge → ombres/probes/renderer ; GI globale → élargir impact justifié.

## Exemple de mission
Après-midi méditerranéen, soleil directionnel, ombres bâtiments et intérieur éclairé naturellement.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

Compétences connexes : [materials-pbr](../materials-pbr/SKILL.md), [performance-optimization](../performance-optimization/SKILL.md), [visual-quality-assessment](../visual-quality-assessment/SKILL.md).


## Adaptation web V2
Pour le runtime principal, transposer les étapes moteur vers Three.js/Rapier et manifests glTF ; Godot uniquement pour export natif. Lire [architecture V2](../../../docs/02-architecture.md) et [protocole de scène](../../../docs/06-data-and-api.md). Respecter identifiants stables, patch atomique et work/stable heads ; ne pas imposer de build Godot pour valider un monde web.
