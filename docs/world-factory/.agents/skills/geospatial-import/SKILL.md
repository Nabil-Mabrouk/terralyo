---
name: geospatial-import
description: "Transformer des données géographiques libres en plan et relief locaux, avec CRS, provenance et licences."
---

# Import géographique

## Activation et mission
Transformer des données géographiques libres en plan et relief locaux, avec CRS, provenance et licences.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
emprise, source OSM/DEM, licence, CRS, échelle, budget taille, autorisation réseau.

## Livrables attendus
données normalisées, coordonnées locales, empreintes, routes/terrain et rapport attribution.

## Procédure opérationnelle
1. Vérifier source, date, droit de réutilisation, règles de téléchargement/API et couverture. Télécharger uniquement emprise utile via voie autorisée ; ne pas scraper cartes/images propriétaires.
2. Choisir CRS métrique adapté à zone, convertir lon/lat et altitude, établir origine locale et matrice inverse, vérifier distance connue. Ne pas interpréter degrés comme mètres.
3. Nettoyer géométries invalides, trous, multipolygones, routes sans connexions ; conserver ID source et attributs. Distinguer hauteur mesurée et estimation (nombre d'étages/valeur par défaut).
4. Générer footprints et centre-lignes, terrain échantillonné, découpage chunks ; conserver bordures et niveaux. Éviter copie exacte d'intérieurs non disponibles ; fictionaliser si demandé.
5. Stocker source brute sous licence adéquate, provenance et transformation ; appliquer attribution et obligations base de données ODbL selon usage, distinguer base dérivée et rendu.

## Critères d’acceptation et tests
Contrôle distances et orientation, géométries valides, pas de déplacement origine, sources documentées et obligations traitées ; droit inconnu bloque publication.

## Échecs et stratégies de récupération
Données incomplètes → remplir hypothèses marquées ; CRS ambigu → suspendre import ; limite serveur → cache et téléchargement conforme, pas contournement.

## Exemple de mission
Importer footprints d'une zone 200 m puis utiliser plan comme inspiration d'une ville fictive.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

