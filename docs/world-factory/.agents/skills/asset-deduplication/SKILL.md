---
name: asset-deduplication
description: "Éviter copies physiques et actifs redondants, préserver les références, provenance et historiques."
---

# Déduplication et stockage

## Activation et mission
Éviter copies physiques et actifs redondants, préserver les références, provenance et historiques.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
blobs, manifests, hashes, similarité locale, références projet, politique de rétention.

## Livrables attendus
groupes exacts/similaires, rapport économie, liens canoniques et propositions de fusion.

## Procédure opérationnelle
1. Calculer SHA-256 sur octets et vérifier taille/contenu avant référence ; hash de manifeste distinct du hash binaire. Un même blob peut être référencé par plusieurs actifs aux licences différentes.
2. Détecter quasi-doublons par métriques mesh, dimensions, tags, hash perceptuel de previews et embeddings locaux ; ne pas fusionner automatiquement sur similarité visuelle.
3. Pour exacts, utiliser CAS sans supprimer manifests/provenance. Pour similaires, comparer sockets, droits, LOD, compatibilité, variantes ; proposer consolidation et migration explicite.
4. Construire graphe de reachability depuis versions publiées, lockfiles, sauvegardes, revisions, jobs actifs et sauvegardes externes connues ; mark-and-sweep en dry run.
5. Quarantaine, délai de rétention, backup vérifié et autorisation avant suppression physique ; aucune suppression de versions épinglées. Mesurer octets évités et taux réemploi séparément.

## Critères d’acceptation et tests
Duplicat binaire stocké une fois, deux références restent lisibles ; test GC protège version épinglée et staging ; provenance préservée.

## Échecs et stratégies de récupération
Hash collision présumée → vérifier octets et isoler ; référence manquante → bloquer GC ; assets similaires avec droits distincts → garder manifests.

## Exemple de mission
15 portes utilisant une texture identique : un blob, 15 refs, pas 15 copies.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)

