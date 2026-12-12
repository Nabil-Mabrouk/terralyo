---
name: asset-generation
description: "Générer uniquement les actifs absents, par script, modélisation ou modèle local/online autorisé, avec contrôle de qualité et droits."
---

# Création d'actifs nouveaux

## Activation et mission
Générer uniquement les actifs absents, par script, modélisation ou modèle local/online autorisé, avec contrôle de qualité et droits.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
besoin manquant, preuve recherche, style, interfaces, budget, capacités et références licites.

## Livrables attendus
actif éditable, dérivés, manifest, historique de génération, previews et tests.

## Procédure opérationnelle
1. Définir silhouette, dimensions, usages, points d'attache, budget texture/mesh et critères. Préférer modélisation paramétrique, kits et textures réelles libres pour architecture.
2. Pour objet unique, choisir technique : script, sculpt/kitbash, photogrammétrie propre, génération 3D optionnelle. Vérifier VRAM, licence du modèle/poids et droits des sorties ; pas d'API payante hors modèles autorisés.
3. Générer source, nettoyer topologie, UV, matériaux, rig/sockets, collisions et LOD ; ne pas utiliser mesh brut sans inspection. Sauvegarder seed, prompt, modèle/version, params et fichiers sources.
4. Rendre turntable, tester moteur et usage, contrôler artefacts typiques : surfaces fondues, faces invisibles, arrière manquant, textures projetées, échelle fausse.
5. Corriger dans limite ; publier candidat validé au catalogue avec tags, licence/provenance et dépendances. Ne pas marquer CC0 automatiquement un output IA.

## Critères d’acceptation et tests
Asset correspond besoin, source éditable ou limitation déclarée, validation technique/visuelle/droits, budget respecté.

## Échecs et stratégies de récupération
VRAM insuffisante → technique procédurale/asset libre ; modèle 3D hallucine → kitbash/génération limitée ; pas de droit clair → ne pas publier.

## Exemple de mission
Créer une enseigne café spécifique comme mesh et texture paramétrable ; utiliser les supports déjà catalogués.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)
- [budget](../../../contracts/budget.md)

