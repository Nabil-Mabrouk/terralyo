---
name: asset-cataloguing
description: "Normaliser, indexer, qualifier et publier les actifs versionnés, y compris audio, matériaux, comportements et générateurs."
---

# Catalogue et publication

## Activation et mission
Normaliser, indexer, qualifier et publier les actifs versionnés, y compris audio, matériaux, comportements et générateurs.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
candidat, fichiers, métadonnées, tests, licence, source, dépendances, version.

## Livrables attendus
manifest validé, blobs SHA-256, index transactionnel, preview et état de publication.

## Procédure opérationnelle
1. Définir ID logique stable, catégorie hiérarchique, tags utiles (style, époque, fonction, matériaux), dimensions/metrics selon catégorie, interfaces, paramètres, licence et provenance.
2. Calculer hash de chaque fichier, rôle source/dérivé, taille, MIME, dépendances exactes et provenance ; copier blobs via écriture temporaire, fsync/rename puis vérifier hash. Ne pas écraser blob existant.
3. Valider manifest et dépendances, test licence/qualité, preview, versions de générateur/outils ; conserver candidat distinct de validated, éviter réemploi de candidat sans dérogation.
4. Dédupliquer identique et comparer similarité ; gérer réservation d'ID/version sous transaction. Publier manifest immuable et index dans même commit logique ; ne jamais changer contenu d'une version publiée.
5. Mettre à jour FTS et métriques, écrire journal, liens vers preuves. Permettre recherche par compatibilité, pas uniquement esthétique.

## Critères d’acceptation et tests
Manifest complet, tous blobs vérifiés, dépendances transitives disponibles, publication idempotente et concurrence testée, droits explicites.

## Échecs et stratégies de récupération
Blob absent → publication bloquée ; hash différent même version → conflit, nouvelle version ; métadonnées incomplètes → candidat.

## Exemple de mission
Enregistrer asset lamp-post-003@1.0.0 avec source Blender, GLB, preview, collider et comportement lumière.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

Compétences connexes : [asset-quality-control](../asset-quality-control/SKILL.md), [asset-versioning](../asset-versioning/SKILL.md), [asset-deduplication](../asset-deduplication/SKILL.md).

- [examples/asset.example.json](../../../examples/asset.example.json)
- [contracts/asset.schema.json](../../../contracts/asset.schema.json)
- [tools/studio_core.py](../../../tools/studio_core.py)
