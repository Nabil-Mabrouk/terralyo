# ADR-terralyo-0002 — Catalogue, retouches locales, rollback et fork (M2, accepté, 2026-12-12)

## Contexte
M2 exige réemploi dédupliqué entre deux mondes, versions immuables, changement local matériau/audio, hashes hors périmètre inchangés, conflit 409 et rollback (docs/09-roadmap-acceptance.md, AT-06/07/08). Le budget reste LOCAL_ONLY : aucun modèle ne peut interpréter un prompt avant M7.

## Décisions
1. **Catalogue par tenant** (`wf_assets`, `wf_asset_versions`, migration `0002_wf`). Une version publiée ne change jamais : même ref + autre contenu → 409 `version_immutable` ; publication identique idempotente. Les octets restent une seule fois dans le CAS (`wf_blobs`) ; l'ACL reste par `BlobRef` (tenant + monde).
2. **Réemploi avant création = cache de générateur.** Clé = hash canonique (générateur, version, ref, paramètres). Hit → aucun octet reconstruit ; même ref avec entrées différentes → 409 (il faut monter la version). Résultat de tâche : `catalogue.reused/created`.
3. **Retouche = surcharge d'instance.** Matériau : `overrides.material` sur l'entité, le maillage partagé et son blob restent intacts ; le runtime clone les matériaux de cette seule instance. Audio : composant `audio` + boucle WAV synthétisée en Python (seed fixe par type → un actif réutilisable), aucun Blender. Hauteur : `transform.scale` + recalcul des enfants (toiture) pour garder leur taille réelle.
4. **Interpréteur local par règles, refus explicite.** Vocabulaire fermé (couleurs, vieillissement, étages, sons, volume) ; hors vocabulaire → 422 `intent_not_understood` avec la liste des demandes prises en charge, ambigu → 422 `intent_ambiguous`. Jamais de devinette. M7 remplacera l'interpréteur, pas le chemin patch/impact/commit.
5. **Impact = graphe typé + requête spatiale + hashes dérivés.** Port de `tools/studio_core.impact` ; AABB monde réelles depuis les bornes GLB (catalogue ou blob) ; voisins d'ombre selon l'élévation du soleil. Hashes `mesh/collision/nav/materials/audio` avant/après publiés dans `revision.committed.impact`. *Limite* : collision et navigation sont des descripteurs dérivés de la scène canonique (boîtes, emprises au sol) tant que Rapier/navmesh n'existent pas (M4) ; rotation non gérée (refus explicite si présente).
6. **Concurrence.** POST refuse base périmée (409 `stale_base`) et branche occupée (409 `branch_busy`). Le worker commit contre la base demandée : un commit concurrent fait échouer la retouche (`stale_base`), sans rebase silencieux.
7. **Rollback = nouveau commit** (diff d'opérations vers la cible) ; preuve par `content_hash` = hash canonique de {entités, environnement}. Les liaisons d'actifs sont append-only (refs immuables), donc la carte `assets` peut garder des refs inutilisées : elles n'entrent pas dans `content_hash`. « Annuler cette retouche » = rollback vers la base de la retouche.
8. **Fork** = nouveau monde dont la révision racine copie le manifeste source ; blobs partagés, nouvelles `BlobRef` seulement.

## Conséquences
- Aucune portée `project/library/studio_migration` : 422 `scope_not_available` tant qu'aucune politique explicite n'existe.
- Robustesse SSE : les lectures DB du flux sont protégées de l'annulation (`asyncio.shield`), sinon une déconnexion client pouvait rendre au pool une connexion asyncpg cassée (le moteur du châssis n'a pas de pre-ping).
