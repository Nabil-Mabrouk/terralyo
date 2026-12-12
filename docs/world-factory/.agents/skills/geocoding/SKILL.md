---
name: geocoding
description: "Résoudre une adresse en coordonnées et AOI via source libre autorisée sans fuite de données."
---

# Geocoding

## Activation et mission
Résoudre une adresse en coordonnées et AOI via source libre autorisée sans fuite de données. Cette compétence V2 complète les contrats V1 ; appliquer AGENTS.md et la priorité web-first. Un skill documentaire n’est pas un handler déjà opérationnel.

## Entrées requises
adresse, pays, source allowlist, rayon. Vérifier droits, versions, révision, tenant et budget avant toute action.

## Livrables attendus
candidats, choix, WGS84, provenance, AOI. Inclure manifest, hashes, preuves et état explicite.

## Procédure opérationnelle
1. Normaliser entrée et limiter débit, ne pas loguer adresse brute.
2. Vérifier conditions et quotas du provider, cache privé compatible licence.
3. Retourner candidats avec précision et source, demander choix si ambigu.
4. Calculer AOI métrique rayon cap et projection adaptée.
5. Stocker ID source et date, protéger données personnelles.

## Critères d’acceptation et tests
Test ambiguïté, erreurs et lat/lon, quota et source contrôlés. Utiliser tests de [réception](../../../docs/09-roadmap-acceptance.md) pertinents ; ne pas annoncer un résultat sans preuve.

## Échecs et stratégies de récupération
Provider inaccessible : fixture/offline ou point fourni, proposer mode fictif explicitement. Maintenir dernière révision stable, journaliser et borner retries.

## Exemple de mission
Résoudre une place française avec rayon 50 m.

## Traces à produire
- run_id, task_id, branch_id, tenant interne, base_revision, entity/chunk/AABB si réel, version skill et durée.
- Émettre tâche démarrée, changements réels, preuves, coûts calculés/réservés/inconnus et résultat ; aucun secret.
- Respecter reuse-first, scope local, tests et checkpoint ; pas de service payant non IA.

## Références à charger selon la tâche
- [Spécification spécialisée](../../../docs/04-geospatial.md)
- [Architecture](../../../docs/02-architecture.md)
- [Production](../../../contracts/production.md)
- [Reporting](../../../contracts/reporting.md)

Compétences connexes : [geospatial-import](../geospatial-import/SKILL.md), [geospatial-data-acquisition](../geospatial-data-acquisition/SKILL.md).
