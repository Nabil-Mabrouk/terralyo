---
name: licence-compliance
description: "Vérifier droits de code, assets, sources GIS, modèles IA et sorties, tenir SBOM et crédits."
---

# Licences et provenance

## Activation et mission
Vérifier droits de code, assets, sources GIS, modèles IA et sorties, tenir SBOM et crédits.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
manifests, sources, licences, conditions, versions modèles, usage projet et distribution.

## Livrables attendus
registre droits, notices, attribution, SBOM, décision autorisé/quarantaine.

## Procédure opérationnelle
1. Pour chaque asset/code/modèle, relever source officielle, auteur, licence/version, date, fichier preuve et conditions exactes ; distinguer gratuit d'open source et droit commercial.
2. Vérifier droit modification/redistribution, attribution, share-alike, usage modèles/poids et outputs ; ne pas présumer que CC-BY-NC est commercial ni que sortie IA est CC0.
3. Pour données OSM, vérifier obligations ODbL selon base dérivée/produit, attribution ; pour photos de référence, droit d'usage distinct du droit de les incorporer.
4. Construire graphe licences transitives et SBOM, détecter conflits ; isoler composants incompatibles, remplacer ou solliciter décision juridique si nécessaire. Aucun achat asset/service.
5. Générer credits et notices pour build, garder preuve source même si lien disparaît ; contrôler secrets, marques, visages et données sensibles. Revalider lors migration.

## Critères d’acceptation et tests
100 % dépendances publiées avec droits explicites et attribution nécessaire, pas de contenu inconnu ni service payé hors IA.

## Échecs et stratégies de récupération
Source introuvable → quarantaine ; restrictions ambiguës → alternative ; attribution manquante → corriger avant export.

## Exemple de mission
Poly Haven CC0 vérifié à date ; un clip audio CC-BY doit conserver auteur et attribution selon licence.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

