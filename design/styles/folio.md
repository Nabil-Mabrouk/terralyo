# Folio · version 1

Une affiche culturelle qui devient un cahier de lecture. Convient aux projets
éditoriaux, studios, pratiques créatives et produits dont le point de vue compte.
Le style est statique : aucune dépendance WebGL, aucune animation nécessaire.

## Composition

Préserver le titre serif monumental et son dernier fragment italique vermillon.
Les marges, filets et numéros organisent la page ; éviter les panneaux arrondis,
ombres de cartes et petits badges en série. L'asymétrie du hero est intentionnelle :
sceau à gauche, description décalée, note marginale à droite. Sur mobile, la
description revient sous le titre et les ornements secondaires disparaissent.
L'étude de cercles est un dessin abstrait, jamais une preuve produit.

Le cahier se lit verticalement : étapes en lignes, principes sur fond encre,
questions dans la marge puis conclusion. Une nouvelle section doit prolonger ce
rythme, par exemple une citation sourcée ou une double page avec un vrai média.
Ne pas transformer toutes les sections en grilles de cartes identiques.

## Personnaliser

Contenu : `frontend/src/design/project.json`. Surcharges locales sous `.folio`
dans `frontend/src/design/project.css` : `--folio-paper`, `--folio-ink`,
`--folio-red`. Palette de départ : #f2eee5 / #26241f / #ba351f.
Georgia donne la voix éditoriale ; Arial garde les notes pratiques sobres.
Conserver un contraste lisible si les couleurs changent. Les titres sont courts,
le texte de description est concret et les noms longs peuvent revenir à la ligne.
Pas de faux millésime, citation, prix ou mention de presse pour faire « magazine ».

## Vérifier

À 390 et 1440 px : titre long, nom long, filets, CTA, ancres, FAQ au clavier.
Les sections workflow, architecture et start restent les destinations du manifeste.
Une commande éventuelle est sélectionnable et revient à la ligne. Garder la
présentation complète sans animation et consigner les décisions dans le brief.
