---
name: gitsky-design
description: Concevoir ou enrichir la landing et les pages publiques de ce projet GitSky en prolongeant son style artistique. Utiliser pour les changements de composition, contenu, médias et interactions ; pas pour les tâches backend sans interface.
---

# Design du projet GitSky

Lire `AGENTS.md`, `design/brief.md`, `design/decisions.md` et
`frontend/src/design/project.json` depuis la racine du projet. Le manifeste
sélectionne un style et une version ; retrouver son guide avec
`frontend/src/design/catalog.json`. Si le style vaut `legacy`, le rendu reste
piloté par `frontend/src/landing-manifest.json` et `landing.css`.

## Construire sur l'existant

- Modifier le contenu, la sélection et `appearance` dans `frontend/src/design/project.json`.
  Les couleurs et polices confirmées dans la galerie y sont conservées. Lire
  `design/customization.md` pour leur contrat et leur priorité sur les tokens CSS.
  Conserver le contrat des champs décrit par `frontend/src/design/types.ts`.
- Placer les surcharges dans `frontend/src/design/project.css` et les nouvelles
  pages dans `frontend/src/domain/`. Ces points d'extension appartiennent au projet.
- Le moteur, les styles sous `frontend/src/design/styles/`, le catalogue et cette
  skill sont partagés. Une nouvelle composition réutilisable relève du châssis ;
  une adaptation locale doit rester locale. Signaler un besoin de nouveau point
  d'extension plutôt que recopier toute la landing.
- Un changement de version de style est intentionnel : vérifier les pages avant
  et après, puis documenter les conséquences dans `design/decisions.md`.

## Décisions artistiques

Partir du résultat attendu par le visiteur. Une section doit apporter une preuve,
expliquer une étape ou permettre une action. Préserver la hiérarchie et le rythme
du style ; ne pas ajouter une grille de cartes pour remplir un vide.

Employer les preuves et les médias du projet. Ne pas inventer témoignages,
clients, résultats chiffrés ou fonctionnalités disponibles. Distinguer une démo
d'un produit utilisable. Garder les CTA reliés à une destination réelle.

Lire uniquement le guide du style sélectionné avant de toucher la composition :
`design/styles/orbital.md` (architecture cuivre), `design/styles/folio.md`
(cahier éditorial ivoire/vermillon), ou `design/styles/prisme.md` (ruban lumineux).
Le champ `guide` du catalogue permet de découvrir les futurs styles. Préserver
la composition du style choisi, pas seulement sa palette. La 3D est décorative : promesse, explications et actions restent en
HTML. Le mode essential doit rester une présentation aboutie.

## Vérification d'un changement visuel

Lancer `npm run typecheck`, `npm test` et `npm run build` depuis `frontend/`.
Observer le rendu à 390 px et à 1440 px, avec un titre long et au clavier.
Vérifier navigation, CTA, absence de débordement horizontal et contraste.
Pour les effets, contrôler aussi réduction des animations, mode essential,
échec WebGL, pause et reprise, et nettoyage lors de la navigation.
Si aucun navigateur n'est disponible, le préciser : les tests DOM ne valident
pas une composition visuelle. Consigner les décisions durables, pas le journal
de chaque commande, dans `design/decisions.md`.
