---
name: materials-pbr
description: "Créer et réutiliser matériaux photoréalistes, échelle physique, maps et variantes d'usure, contrôler shader et coût."
---

# Matériaux PBR

## Activation et mission
Créer et réutiliser matériaux photoréalistes, échelle physique, maps et variantes d'usure, contrôler shader et coût.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
surface, usage, style, UV/densité, textures libres, shader et budget VRAM.

## Livrables attendus
matériau versionné, maps, paramètres, preview et validation.

## Procédure opérationnelle
1. Chercher matériau existant, choisir albedo/base color sans éclairage baked parasite, roughness, metallic, normal, AO selon besoin ; vérifier conventions glTF/Godot, couleurs sRGB pour albedo et data linéaires.
2. Calibrer répétition en mètres, UVs et texel density ; différencier bois, pierre, métal, peinture et verre physiquement. Ne pas mettre metallic sur plâtre ; éviter roughness constante partout.
3. Appliquer variation et usure liée aux causes : ruissellement, contacts, salissures bas murs, exposition soleil. Utiliser decals/vertex masks et tiling varié sans coût disproportionné.
4. Préparer variantes 1K/2K/4K selon distance, compression/mips et texture packing compatible ; instancier matériaux et overrides per-instance sans changer master.
5. Rendre sous lumière neutre et finale à plusieurs angles, vérifier normal map, répétition, seams, reflets, silhouette et VRAM ; publier manifest/licence.

## Critères d’acceptation et tests
Maps correctes, échelle réaliste, pas de clipping ni shader error, hash de mesh inchangé lors changement matériau, budget testé.

## Échecs et stratégies de récupération
Surface plastique → roughness, normal scale, lumière ; moiré → mipmaps/densité ; texture trop grande → profil et downscale ciblé.

## Exemple de mission
Enduit minéral ancien avec masque salissure et roughness, variante locale café, geometry hash inchangé.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)


## Adaptation web V2
Pour le runtime principal, transposer les étapes moteur vers Three.js/Rapier et manifests glTF ; Godot uniquement pour export natif. Lire [architecture V2](../../../docs/02-architecture.md) et [protocole de scène](../../../docs/06-data-and-api.md). Respecter identifiants stables, patch atomique et work/stable heads ; ne pas imposer de build Godot pour valider un monde web.
