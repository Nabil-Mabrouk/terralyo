# Orbital v1

Une architecture qui prend forme : encre chaude, crème, cuivre et modules en
lévitation. Adapté aux produits qui organisent ou assemblent des éléments.

## Composition

Hero en deux colonnes : promesse typographique à gauche, sculpture à droite.
La dernière partie du titre est en serif italique, comme une signature. Un seul
accent cuivre, réservé à cette signature, aux actions et au cœur de la scène.
Les séparateurs fins, numéros et légendes structurent le reste de la page.
Alterner zone immersive sombre et section claire pour les bénéfices concrets.

Les chapitres interactifs représentent un déroulement réel : leurs libellés,
descriptions et lignes de détail viennent du contenu du projet. Garder des
titres de carte courts ; donner les explications dans les descriptions.

## Tokens et extension

Surcharges dans `frontend/src/design/project.css`, sous `.orbital` :
`--orb-bg`, `--orb-fg`, `--orb-muted`, `--orb-accent`, `--orb-paper`.
Le manifeste contient les textes et trois `scene_labels` : ils expliquent la
métaphore sans dépendre de WebGL. Aucun contenu GitSky n'est codé dans le style.

## Effet 3D

La scène assemble trois niveaux de modules. Le bouton Déployer/Assembler change
leur espacement ; le pointeur infléchit doucement la vue. L'effet s'arrête hors
écran, en onglet masqué ou sur demande. `effects: essential`, réduction des
animations et échec WebGL conservent la sculpture CSS statique.
Ne pas mettre de texte, de formulaire ou de navigation uniquement dans le canvas.
Conserver le chargement dynamique et la libération des ressources GPU.

## Ajouter un autre style

Créer `frontend/src/design/styles/<id>/Landing.tsx` exportant un composant avec
`{ project: DesignProject }`, ses styles CSS bornés à sa classe racine et un guide
dans `design/styles/`. Ajouter l'entrée correspondante à `catalog.json` : c'est
la source du registre pour le générateur et le frontend. Utiliser une nouvelle
version/id en cas de rupture ; garder l'ancienne implémentation disponible.
Pour la galerie, fournir `thumbnail` (SVG dans `frontend/public/design/`),
`description`, `description_en`, `effects`, `default_effects` et `starter` dans
le catalogue. Le starter JSON, relatif au dossier `frontend/src/design`, contient
`content` et `brief` ; `__PROJECT_NAME__` et `__PROJECT_DESCRIPTION__` sont remplacés
par le serveur. L'aperçu et la création utilisent ce même assemblage. Reconstruire
le frontend du dashboard avec le catalogue pour rendre le nouveau style disponible.
Fournir une config d'exemple et vérifier génération, rendu mobile, clavier,
effets désactivés et mise à jour sans perte du contenu projet.
