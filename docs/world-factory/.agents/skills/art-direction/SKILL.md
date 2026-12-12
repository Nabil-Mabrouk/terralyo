---
name: art-direction
description: "Fixer une grammaire visuelle photoréaliste cohérente, locale et réutilisable ; produire style bible et références."
---

# Direction artistique

## Activation et mission
Fixer une grammaire visuelle photoréaliste cohérente, locale et réutilisable ; produire style bible et références.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
brief, références licites, climat, période, usages, contraintes de rendu.

## Livrables attendus
style bible, palette, catalogue matériaux, règles de silhouette, références positives/négatives et shots.

## Procédure opérationnelle
1. Sélectionner références par architecture, matériaux, végétation, mobilier, lumière et échelle humaine. Enregistrer URLs, licence, source et usage (référence vs actif exploitable).
2. Définir 3–5 familles de formes, variations permises, contrastes et palette en termes de matériaux physiques, pas simple couleur. Assigner un niveau de vieillissement à chaque quartier.
3. Donner règles de cohérence : époque des enseignes, climat, densité végétale, état d'entretien, types de toits, taille des fenêtres. Prévoir exceptions justifiées (bâtiment repère).
4. Définir caméra de validation à hauteur humaine, contre-jour, gros plan et vue générale ; mêmes réglages pour comparaisons. Choisir rendu réaliste sans bloom ou saturation masquant défauts.
5. Tester un moodboard construit avec vrais assets et un bloc de rue ; ajuster bible avant production massive. Réutiliser preset en future variante, publier version.

## Critères d’acceptation et tests
Au moins un exemple positif/négatif par règle critique, assets cohérents avec style, tests en lumière neutre et scène finale.

## Échecs et stratégies de récupération
Uniformité artificielle → variations contrôlées par fonction/âge ; look plastique → revoir roughness/échelle/éclairage avant post-process.

## Exemple de mission
Méditerranée : enduits minéraux, pierre claire, volets bois, ombres profondes, végétation adaptée ; ne pas mélanger chalets alpins sans justification.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [quality](../../../contracts/quality.md)
- [production](../../../contracts/production.md)

