---
name: environmental-audio
description: "Créer soundscapes, SFX et musique libres, spatialiser et modifier indépendamment de la géométrie."
---

# Audio environnemental

## Activation et mission
Créer soundscapes, SFX et musique libres, spatialiser et modifier indépendamment de la géométrie.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
zones, événements, sons sources, licence, ambiance, mix cible et budget mémoire.

## Livrables attendus
assets audio, buses, zones, presets, événements, tests et previews.

## Procédure opérationnelle
1. Chercher bibliothèque par source/ambiance/loop, vérifier licence et attribution par fichier ; enregistrer provenance (enregistrement propre, CC0, autres droits). Ne pas utiliser musique protégée sans droit.
2. Nettoyer bruit/clipping, ajuster gain, sample rate et canaux selon usage (mono pour source 3D, stéréo pour lit musical), créer loop sans clic et fades ; garder WAV source, dérivé Ogg/WAV selon cible.
3. Organiser buses master/music/ambience/sfx/dialogue, niveaux headroom et ducking ; spatialiser source 3D avec attenuation et max distance, zones intérieures/reverb et transitions.
4. Déclencher sons via événements interactions, variations seed/pitch légères, limiter voices simultanées ; aucun LLM nécessaire en runtime pour mix.
5. Écouter en scène casque et haut-parleurs si possible, mesurer peaks et absence clipping, transitions et distance ; versionner presets et assets, changer une piste sans toucher meshes/nav.

## Critères d’acceptation et tests
Source licite, loop propre, son localisé et intelligible, pas de saturation, geometry hashes inchangés lors patch audio.

## Échecs et stratégies de récupération
Clic loop → crossfade/zero crossing ; musique trop forte → bus gain/duck ; occlusion incohérente → zone/attenuation ; absence audio → not_run auditif.

## Exemple de mission
Fontaine mono spatiale et ambiance place stéréo ; diminuer fontaine de 6 dB par override local.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

Compétences connexes : [asset-search](../asset-search/SKILL.md), [asset-cataloguing](../asset-cataloguing/SKILL.md), [scene-patching](../scene-patching/SKILL.md), [regression-testing](../regression-testing/SKILL.md).

