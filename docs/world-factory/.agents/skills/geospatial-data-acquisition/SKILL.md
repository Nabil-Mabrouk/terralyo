---
name: geospatial-data-acquisition
description: "Acquérir, mettre en cache et tracer les jeux de données ouverts pour une AOI limitée."
---

# Geospatial Data Acquisition

## Activation et mission
Acquérir, mettre en cache et tracer les jeux de données ouverts pour une AOI limitée. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
AOI, registry sources, licence, CRS, quotas. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
raw blobs, manifests source, features normalisées. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Préflight disponibilité, dataset version, licence, droit redistribution, taille.
2. Requête bornée vers allowlist HTTPS, cache hash, timeout et quotas, pas SSRF.
3. Parser isolé GDAL/GeoPandas/PDAL si requis, vérifier CRS et géométries.
4. Découper AOI et marge, conserver source IDs, classifications et dates.
5. Rejeter sources incompatibles, publier provenance et attribution.

## Critères d’acceptation et tests
Fixture offline, données manquantes visibles, aucun fetch arbitraire, hash et licence enregistrés. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Si téléchargement trop lourd réduire AOI/choisir extract ; si droits inconnus bloquer. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Importer emprises IGN et routes OSM autorisées.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/04-geospatial.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [geocoding](../geocoding/SKILL.md), [licence-compliance](../licence-compliance/SKILL.md), [security-sandbox](../security-sandbox/SKILL.md).
