---
name: asset-search
description: "Résoudre un besoin par catalogue avant création, filtrer licences, compatibilité, qualité et coût."
---

# Recherche et réutilisation d'actifs

## Activation et mission
Résoudre un besoin par catalogue avant création, filtrer licences, compatibilité, qualité et coût.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
besoin structuré, catégorie, style, dimensions, interfaces, qualité minimale, budget performance, licence.

## Livrables attendus
candidats classés, décision exact/variant/generator/import/new et justification.

## Procédure opérationnelle
1. Normaliser termes et contraintes obligatoires, interroger SQLite FTS par tags/catégorie/sockets/versions ; exclure assets non validés, incompatibles ou droits incertains.
2. Calculer correspondance dimensionnelle et interfaces, puis score style/qualité/coût adaptation ; embeddings locaux optionnels sur metadata/miniatures, jamais substitut aux filtres durs.
3. Inspecter top candidats via previews et manifest, vérifier hashes, disponibilité et dépendances ; chercher variants et générateurs avant source externe.
4. Évaluer temps/coût mesuré des options : réemploi, overrides, dérivation, générateur, import libre, création. Sélectionner meilleur candidat compatible, documenter rejet.
5. Enregistrer décision par exigence et compteur de réutilisation ; si aucun, émettre besoin manquant et passer à acquisition ou génération. Pas de doublon créé par travailleurs concurrents (lock par besoin normalisé).

## Critères d’acceptation et tests
Recherche exécutée et enregistrée avant chaque création ; test exact match, incompatible socket et licence inconnue ; pas d'usage de service de recherche payant.

## Échecs et stratégies de récupération
Tags pauvres → enrichir metadata validée ; similarité élevée mais mauvais pivot → refuser ou variante testée.

## Exemple de mission
Porte bois 0,95 m extérieure : réutiliser master avec override couleur plutôt que créer une nouvelle géométrie.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [budget](../../../contracts/budget.md)

Compétences connexes : [asset-cataloguing](../asset-cataloguing/SKILL.md), [asset-deduplication](../asset-deduplication/SKILL.md), [asset-customization](../asset-customization/SKILL.md), [asset-acquisition](../asset-acquisition/SKILL.md).

