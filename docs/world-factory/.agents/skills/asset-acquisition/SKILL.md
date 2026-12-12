---
name: asset-acquisition
description: "Télécharger, importer et vérifier assets externes gratuits, sans dépendance payante ni risque de provenance."
---

# Acquisition d'actifs gratuits

## Activation et mission
Télécharger, importer et vérifier assets externes gratuits, sans dépendance payante ni risque de provenance.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
besoin non résolu, sources approuvées, conditions licence, budget taille, réseau autorisé.

## Livrables attendus
source originale, licence et provenance, candidat normalisé, vérification sécurité.

## Procédure opérationnelle
1. Prioriser bibliothèques CC0 comme Poly Haven/ambientCG et sources aux droits vérifiables ; vérifier licence par asset, inclure attribution si requise et restrictions (usage commercial, redistribution, dérivés).
2. Télécharger depuis URL officielle/API autorisée, vérifier taille/hash si fourni, conserver date, ID source, fichier de licence et preuve. Limiter téléchargements, cache et réutiliser.
3. Isoler archive, vérifier traversal/symlinks, fichiers exécutables, macros/scripts et taille décompressée ; ne pas activer auto-run Blender pour source non auditée.
4. Importer en staging, normaliser unités/orientation, textures et format, corriger mesh et colliders ; ne pas altérer original. Construire manifest avec source, droits et dépendances.
5. Valider qualité, droits, budget et preview ; publier uniquement si tous les gates satisfaits. Si attribution obligatoire, l'inclure dans build/crédits et registre.

## Critères d’acceptation et tests
URL/licence/horodatage présents, asset utilisable dans jeu cible, hash enregistré, pas de paiement, pas de téléchargement illicite.

## Échecs et stratégies de récupération
Licence inconnue → quarantaine ; licence incompatible → alternative ; asset énorme → variante LOD en conservant attribution.

## Exemple de mission
Télécharger texture pierre CC0, enregistrer original et variante 2K, partager les maps par hash.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

