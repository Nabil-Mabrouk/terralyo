# ADR-terralyo-0004 — Mode jouer : couche gameplay canonique, gate jouable, stable head, Rapier et sauvegardes (M4, accepté, 2026-12-12)

## Contexte
La gate M4 (docs/09-roadmap-acceptance.md) exige :
- spawn, cinq bâtiments, collision avec un mur, ouverture d'une porte, objet et son ;
- caméra et manette réelle si possible ;
- un mode jouer stable pendant qu'un build continue.

Le test d'acceptation est AT-09 : pas de traversée de mur ni de chute dans le terrain, porte ouverte/fermée, retour d'interaction, audio spatial, clavier/manette, test matériel explicitement noté s'il n'a pas été fait, stable head isolé des prévisualisations.

Jusqu'à M3, `stable_head` existait en base mais n'avançait jamais (`promote_stable` n'était appelé nulle part) et le bouton « Jouer » était désactivé. Le monde greybox n'a ni porte, ni objet, ni point d'apparition, ni politique de collision.

## Décisions
1. **Le gameplay est de la donnée canonique, pas une déduction du client.**
   - Nouveau générateur déterministe `terralyo.gameplay@1.0.0` (`generators/gameplay.py`) : café-pavillon 7 × 7 m avec une vraie baie de porte, table, battant de porte pivotant sur son gond, lanterne, fontaine, marqueur de spawn. Assets GLB au catalogue, réutilisés entre mondes.
   - Chaque entité maillée porte un composant `collision` explicite : `box`, `boxes`, `mesh` ou `none`. Les volumes greybox reçoivent une boîte unité (elle suit l'échelle, donc « ajoute un étage » met la collision à jour sans rien recalculer). Les toitures, le terrain et la rue utilisent `mesh`.
   - Interactions typées sur l'entité : `door` (`open_deg`, collider `kinematic`), `pickup` (`item`, non solide), `toggle_audio` (source sonore existante). État initial dans `initial_state`.
   - Le spawn est une entité (`components.spawn`, `components.play.bounds_m`, masquée en jeu).
2. **Tâche `gameplay.setup`, puis gate `play.validate` qui seule déplace `stable_head`.**
   - `gameplay.setup` est idempotente : rien à changer, pas de révision vide.
   - `play.validate` vérifie sur la tête de travail : spawn unique, dans les limites, posé sur un sol, capsule libre de tout collider solide ; toutes les entités maillées ont une politique de collision ; interactions bien formées. Rapport complet dans le résultat de la tâche.
   - Si la gate passe, `complete_task` promeut la révision **validée** (CAS) : si la tête a bougé entre-temps, refus `stale_base`, la stable ne bouge pas. Si la gate échoue, la tâche échoue et la stable reste l'ancienne.
   - Le plan de création ajoute ces deux étapes. Une retouche sur un monde jouable ajoute `play.validate`. Un retour arrière ou une restauration crée une prévisualisation non validée : la stable ne suit pas. `POST …/playable` relance setup + gate (mondes M1–M3 existants, ou après un retour arrière).
   - La gate est structurelle (boîtes englobantes). Elle ne remplace pas la vérification physique réelle, faite dans le navigateur (point 4).
3. **Le mode jouer ne lit que la stable.**
   - Il charge `snapshot?revision=<stable_head>` dans un second `SceneRuntime` en mode `play` (sans orbite, sans aides de calibration) ; le viewport du studio est suspendu.
   - Les révisions de prévisualisation n'atteignent jamais la partie. Un nouvel événement `revision.stable` affiche un badge ; l'adoption se fait **en pause uniquement** : nouvelle scène + nouvelle physique, vérification du spawn dans Rapier, migration de l'état. Si la nouvelle version n'est pas jouable ici, l'ancienne est remise en place.
4. **Physique Rapier (`@dimforge/rapier3d-compat` 0.21.0, Apache-2.0, chargé à la demande).**
   - Colliders construits depuis les composants `collision`, avec les matrices monde du rendu. Portes = corps cinématiques pivotés autour du gond. Murs invisibles sur les limites ; chute sous la limite = retour au spawn.
   - Joueur = capsule cinématique (rayon 0,35 m, hauteur 1,8 m) avec le contrôleur de personnage de Rapier (marches de 0,35 m, accroche au sol, pentes 50°), pas fixe de 1/60 s, rattrapage jusqu'à 0,25 s par image (le jeu reste en temps réel à quelques images par seconde).
5. **Entrées par actions, pas par codes matériels.**
   - Clavier `KeyboardEvent.code` (ZQSD sur AZERTY = WASD physique), souris en pointer lock demandé par geste (glisser pour regarder si refusé), Gamepad API lue à chaque image.
   - Zone morte radiale 0,15 réglable, diagonales normalisées, A interagir, B annuler, X ramasser, Y sauter, gâchette droite courir, Start pause. Remapping clavier et manette, sensibilité, inversion Y, persistés en `localStorage`.
   - La disposition n'est jamais présumée : `mapping !== "standard"` est affiché ; les boutons sont nommés A/B/X/Y seulement pour une disposition standard.
   - Un appui plus court qu'une image compte quand même (clavier).
6. **Sauvegardes serveur par utilisateur et branche** (`wf_play_saves`, migration `0004_wf`).
   - État strict et plafonné (16 Kio) : position/orientation, drapeaux booléens par `entity_id`, inventaire. Il est lié à la révision **stable** où il a été pris (une prévisualisation est refusée).
   - Migration côté client (`playSave.ts`) vers une autre stable : drapeaux gardés seulement si l'entité existe avec le même type d'interaction, objets gardés seulement si le monde les définit encore, retour au spawn si la position est hors limites ou n'est plus libre dans Rapier ; chaque perte est expliquée à l'utilisateur.
   - Un lecteur (viewer) peut sauvegarder : c'est son état, pas une modification du monde.
7. **Audio** : AudioContext débloqué par le clic de départ, son coupable globalement ; fontaine positionnelle activable ; retours sonores procéduraux (porte, objet, activation) placés dans la scène. Aucun fichier son externe.

## Conséquences
- Un monde créé depuis M4 se termine avec une stable jouable ; les mondes antérieurs passent par « Rendre jouable ».
- Le build de production embarque Rapier dans un chunk séparé, chargé seulement à l'ouverture du mode jouer.
- Limites assumées : pas de navmesh (les agents/PNJ ne sont pas au MVP), pas de collision caméra (vue à la première personne), pas de test sur manette physique dans cette session (manette synthétique en E2E), gate serveur conservatrice sur les maillages (boîtes englobantes).
