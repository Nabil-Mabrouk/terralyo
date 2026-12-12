# Direction artistique, expérience et système visuel

## Intention
« Un studio de création cinématographique en direct », pas un dashboard SaaS ordinaire ni une console de logs. La scène 3D occupe environ 70–85 % de l'espace desktop. Fond anthracite #101318, surfaces #1c222b, texte #e7edf3, secondaire #aab4c0, accent turquoise #78c9b5, ambre pour travail en cours, rouge pour erreurs réelles. Typographie système/Inter si licence vérifiée, petites données tabulaires, grands titres uniquement accueil. Contraste WCAG AA cible, focus clavier, labels pour icônes. Les overlays n'altèrent pas la colorimétrie de la scène. Pas d'animation décorative dominante. Le style artistique de chaque monde est distinct du style UI.

## Layout desktop de référence (1440×900)
```
┌──── marque / monde / mode / commande / budget / pause / jouer ────┐
│ Monde & recherche │                                         │ Agents │
│ Arbre filtrable   │         VIEWPORT 3D IMMERSIF             │ Tâches │
│ district / objet  │   orbit / inspection / follow / live    │ QA     │
│ provenance        │                                         │ objet  │
├───────────────────┴─────────────────────────────────────────┴───────┤
│ Timeline : v1 plan | v2 volumes | v3 détails | v4 matière | v5 play   │
│ événements / lecture / comparateur / retourner au direct             │
└─────────────────────────────────────────────────────────────────────┘
```
Panneaux redimensionnables (min 220 px), raccourcis pour plein écran et fermeture ; sauvegarde locale de préférences non sensibles. Desktop prioritaire ; mobile consultation et navigation simplifiées, pas promettre mêmes FPS. Sur petit écran, scène et timeline en priorité. Panneaux virtualisés quand >1000 entités/événements ; ne pas recalculer React à chaque tick physique.

## Progression visible
0 brief et carte/plan réel ; 1 terrain et routes ; 2 greybox en volumes (matériaux neutres), 3 composants architecturaux, 4 PBR et HDRI, 5 détail/vegetation/ambiance, 6 éclairage et QA visuelle, 7 collisions/interactions et stable jouable. Cette liste décrit une progression typique et non un verrou linéaire : une équipe peut travailler sur plusieurs zones. Chaque artefact rendu reçoit ID, stage, timestamp, provenance et status. Montrer les modifications au niveau du composant quand réellement disponibles. Utiliser overlays de sélection, bounding boxes, labels agent/task et diff local. Si une importation est atomique, ne pas simuler de fausses petites étapes ; la transition visuelle peut prendre 150–350 ms selon reduced motion. Le shader de ghost n'implique pas que la géométrie soit validée.

## Caméra réalisateur
File de highlights provenant uniquement d'événements persistés (entity upsert visible, QA issue ciblée, milestone, correction). Score déterministe : importance étape, zone, nouveauté, distance caméra, qualité preuves. Débouncer et grouper une rafale. Cadrer AABB et plancher, min/max distance, collision/occlusion pour vues au sol. Interpolation amortie, durée max 1,5 s comme défaut, user interaction désactive follow, pas de mouvement en jeu ni en reduced motion. Montrer un texte factuel « toiture B007 ajoutée » et non « l'agent pense... ». Follow Agent suit la tâche courante, stop si elle devient non spatiale. En cas de chargement, conserver cadrage précédent et indiquer en attente.

## Timeline et comparison
Chaque milestone crée miniature capturée depuis scène réelle + caméra/settings/version. Pour comparer une façade : révisions A/B, ID stable, caméra partagée, même résolution et éclairage de référence (ou différence signalée), afficher différence de coût, triangles, score et constats. Si A/B utilise des assets non disponibles, afficher indisponibilité. Une capture client est marquée preuve client non fiable jusqu'à QA contrôlée. Une révision preview rejetée reste visible selon rétention mais pas jouable. Live/replay sont états distincts ; bouton retour direct restaure snapshot si événements manquants.

## Photoréalisme (rendu temps réel)
Physically based materials (baseColor sRGB, normal/roughness/metallic/AO données linéaires), UV métriques, texture tiling raisonnable, normal maps et variations guidées. HDRI libre, tone mapping/exposition mesurés, ombres de soleil, contact shadows/AO lorsque performance le permet ; pas de bloom excessif. Créer une scène de calibration avec sphères roughness/métal, grille 1 m, carte grise et cube repère. Comparer captures de rue, aérienne, matériau, intérieur, nuit si demandé. Valeurs initiales à calibrer : textures 1K/2K pour surfaces récurrentes, 4K réservé hero, limiter lumières dynamiques projet, shadow maps dimensionnées selon qualité. Le rendu Blender hors ligne ne représente pas nécessairement le rendu réel navigateur ; QA finale sur Three.js. WebGL2 baseline, WebGPU opt-in sur profils testés, fallback lisible sans shaders incompatibles.

## Critique visuelle et corrections
Chaque issue a id, entity/component, screenshot, camera, description observable, gravité, confiance, hypothèse, correction locale proposée, coût estimé et test. Prioriser défauts structurels et gameplay avant cosmétique. Critique IA facultative, utiliser tests déterministes et revue humaine ; pas de score global auto-certifiant. 3 itérations visuelles max par tâche initialement ; conserver meilleure version validée, mesurer avant/après et stopper si stagnation. À défaut de worker graphique, exécuter tests géométriques et marquer visual QA non exécuté ; ne pas présenter un rendu de référence internet comme preuve.

## Performance et accessibilité
Cibles initiales à mesurer : viewport shell visible rapidement, événement commit→client p95 <2 s hors transfert de blob en LAN, temps premier greybox <60 s pour fixture locale sur machine profilée (pas SLA Contabo), 30 FPS à 1080p profil desktop nommé, 1% low >=24 FPS, cache/refcount et 20 cycles de patch sans croissance mémoire non bornée. Définir poids de download, triangles visibles, draw calls et VRAM proxy ; échantillonner réel au runtime. Adapter résolution/DPR et LOD sans changer le canonique. Text alternative pour progression, ARIA live polie et coalescée, clavier complet pour actions de production, reduced motion, pause/mute, mapping manette. Les statuts ne reposent pas exclusivement sur couleur.
