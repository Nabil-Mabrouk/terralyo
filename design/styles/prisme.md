# Prisme · version 1

Une expérience contemplative et lumineuse pour un projet d'exploration, un outil
créatif ou un produit scientifique. Son motif est un ruban noué, pas une pile de
modules. Ne pas reprendre la composition bicolonne ou l'accent cuivre d'Orbital.

## Composition et voix

Hero centré : courte amorce, titre sans-serif ample, fragment lavande, description,
deux actions puis sculpture. Le titre reste au-dessus du canvas et lisible même
si WebGL échoue. La légende à trois éléments relie la forme au propos du projet.
La trajectoire se déploie horizontalement sur desktop, verticalement sur mobile ;
les principes deviennent ensuite des lignes. Conserver les grandes respirations,
les filets translucides et les aplats bleu nuit. Éviter la multiplication de
dégradés, particules, effets de verre ou halos derrière chaque texte.

Surcharges dans `frontend/src/design/project.css`, sous `.prisme` :
`--prism-bg`, `--prism-fg`, `--prism-muted`, `--prism-accent`, `--prism-cyan`.
Palette #080b1b / #f1f3ff / #afb7d0 / #a69bff / #76e4ec.
Les choix `appearance.colors.accent` et `secondary` du manifeste actualisent
aussi le ruban 3D, sans recréer son renderer. Les autres paramètres de sculpture
restent dans `styles/prisme/scene.ts` au niveau du châssis.

## Sculpture Three.js

Un tube sur courbe nouée porte un dégradé violet/cyan et un écho filaire.
Le pointeur infléchit la vue ; « Ouvrir le ruban » change les proportions,
« Pause » arrête la boucle. Ne jamais encoder une donnée essentielle dans le
canvas. Les boutons HTML restent utilisables au clavier.
`essential` et la préférence de réduction des animations ne chargent pas Three.js.
Le dessin CSS à trois ellipses est une composition de repli, pas un écran d'erreur.
L'import est différé jusqu'à proximité de la zone visible ; le renderer s'arrête
hors écran et quand l'onglet est masqué. Conserver DPR ≤ 1,5, nettoyage GPU,
gestion de perte de contexte et arrêt des observateurs à la sortie de page.
N'ajouter post-traitement ou textures qu'avec un budget mesuré sur mobile.

## Vérifier

390 et 1440 px, titre et nom longs, ancres et FAQ au clavier, ouverture et pause,
essential, reduced-motion et WebGL indisponible. Vérifier que le ruban ne masque
aucune action et que la navigation entre aperçus libère ses ressources.
Le contenu de départ décrit un projet en préparation : remplacer par des preuves
réelles, jamais par des statistiques inventées pour habiller le style.
