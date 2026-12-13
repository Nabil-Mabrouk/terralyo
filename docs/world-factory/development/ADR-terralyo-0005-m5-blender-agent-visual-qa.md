# ADR-terralyo-0005 — Blender sur agent distant, assets paramétriques, QA visuelle bornée et mesure de performance (M5, accepté, 2026-12-13)

## Contexte
La gate M5 (docs/09-roadmap-acceptance.md) exige :
- des GLB avec leurs sources et un manifeste ;
- une calibration à 1 m ;
- 4 vues réelles ;
- une cible de performance mesurée ;
- 3 itérations de QA locales.

Les tests d'acceptation sont :
- **AT-10** : captures réelles sous quatre angles, constat, correction locale, avant/après, itérations bornées, meilleure version stable, aucun défaut caché ;
- **AT-13** : profil matériel et navigateur, cible 1080p à 30 i/s avec un 1 % bas ≥ 24 i/s, p95 de la durée d'image, poids chargé. Résultats réels, sinon « partiel ».

ADR-0001 a fixé que Blender ne tourne pas sur le VPS. Il tourne sur le PC du créateur, via un claim/lease en HTTPS sortant. Rien n'est ajouté à l'image serveur.

## Décisions

### 1. Blender épinglé, scripts approuvés, aucun code envoyé par le serveur
- **Version.** Blender 4.5.17 LTS, vérifiée à chaque exécution (`blender --version`).
- **Bundle.** Les scripts sont ceux de `app/domain/worldfactory/blender/scripts/` (bundle). Leur hash (LF normalisé) doit égaler `registry.APPROVED_BUNDLE_SHA256`. Toute modification d'un script exige de mettre ce hash à jour en revue.
- **Contenu d'une tâche.** Une tâche ne transporte qu'un nom de script et des paramètres validés par un schéma (`registry.SCHEMAS`).
- **Lancement.** `blender -b --factory-startup --disable-autoexec -noaudio --python-exit-code 3`, environnement minimal, délai d'expiration (Blender est tué à l'échéance ou à l'annulation).
- **Sorties.** Elles sont relues : liste blanche d'extensions, 20 Mo maximum, GLB analysé.
- **Côté serveur.** Le serveur revérifie la version de Blender et le hash du bundle avant toute publication.

### 2. Assets paramétriques au catalogue, avec sources et manifeste
Scripts :
- `materials` : bibliothèque PBR partagée.
  - Textures procédurales périodiques, UV métriques (1 UV = 1 m).
  - Échelle donnée par `KHR_texture_transform`.
  - Normal et ORM à demi-résolution.
- `sky` : ciel Nishita en HDR.
  - Rendu équirectangulaire par Cycles.
  - Normalisé pour que l'éclairement horizontal (ciel + soleil) vaille π.
  - Orientation vérifiée à moins de 3°, sinon échec.
- `calibration` : plaque de 6 × 4 m, cube de 1 m, carte grise 18 %, sphères de rugosité et de métal.
- `ground` : sol, rue et place, avec des surfaces d'appui déclarées.
- `building` : façades à travées, ouvertures avec tableaux, volets, garde-corps, boutique, porte, socle, bandeaux, corniche, toiture à deux pans ou en croupe, cheminée.
  - Le rapport donne la boîte de collision (murs) et la porte.
- `furniture` : banc, lampadaire, terrasse, borne, jardinière, corbeille.
- `vegetation` : platane et petit arbre, en trois niveaux de détail (LOD) marqués `wf_lod_max_m`.

Publication :
- **Ref.** `<clé>-<hash8>@1.0.0`.
- **Clé de cache.** Hash canonique de {générateur, version, bundle, Blender, script, paramètres}.
- **Fichiers.** Le fichier runtime (GLB ou HDR) est accompagné de la source `.blend` compressée et d'un aperçu PNG.
- **Manifeste.** Licence « générée par script approuvé », rapport du script, build (durée, worker, versions), `bounds_m`.

Réutilisation :
- Si tous les assets d'une étape existent déjà avec la même clé de cache, le plan prend `catalogue.reuse` (CPU) au lieu de lancer Blender.

### 3. Agent distant : jeton, claim et lease en HTTPS sortant
Jetons :
- Format `wfw_<id>_<secret>`. Le serveur ne stocke que le SHA-256 du secret.
- Un jeton est lié à un tenant, à des capacités (`blender`, `browser`) et à une échéance de 90 jours ; il est révocable.
- Création réservée au propriétaire ; le jeton est affiché une seule fois.

Routes `/api/wf/v1/remote/` :
- `claim` (limité au tenant du jeton) ;
- `heartbeat` (renouvelle le bail ; le serveur y applique aussi le délai de la tâche) ;
- `PUT artifacts/{nom}` (fence, hash, taille et format vérifiés ; types limités par sorte de tâche) ;
- `complete` et `fail`.
- Pour les tâches navigateur seulement : `snapshot` et `blobs`, restreints aux assets de la révision capturée.

Identité et sécurité :
- Identité du worker : `remote:<token8>:<nom>`. Aucun nom de machine n'est envoyé.
- La publication passe par `finalize_*` côté serveur, jamais sur la seule parole de l'agent.

Superviseur :
- Une étape prête dont la capacité (hors CPU) n'est offerte par aucun worker vivant, pendant `WF_NO_WORKER_GRACE_SECONDS` (60), bloque le run avec `no_worker` et un message clair.
- On reprend le run après avoir lancé l'agent.

### 4. Assemblage : un seul révision, des corrections locales ensuite
Remplacements :
- Les volumes greybox deviennent des bâtiments Blender : échelle 1, toitures enfants supprimées, rotation de 180° côté est, collision « boîte murs », porte en composant.
- Le terrain et la rue passent aux nouveaux GLB, avec collision `mesh`.

Environnement :
- Il reçoit la bibliothèque de matériaux, le ciel (intensité du soleil mesurée, horizon), l'exposition et la référence de calibration.

Placement :
- Volontairement naïf et déterministe, à y = 0 : platanes tous les 9 m, lampadaires, bancs autour de la fontaine, terrasse devant le café (y compris dans la zone de la porte), bornes, corbeilles, jardinières.
- La QA doit trouver et corriger ces défauts, pas les cacher.

### 5. QA visuelle réelle et bornée
Captures :
- Un agent navigateur (Playwright piloté depuis Python, Edge du système, GPU réel) ouvre `/wf-capture` : le vrai runtime three.js, pas un rendu Blender.
- Les requêtes vers l'API sont interceptées et authentifiées par l'agent. Le jeton n'entre jamais dans le JavaScript de la page ; tout autre appel API de la page est bloqué.
- Quatre caméras fixes (rue, aérienne, place, façade). JPEG envoyés, avec luminance moyenne, écrêtage, matériaux absents, erreurs et compteurs du renderer.

Revue (`qa.review`), règles déterministes sur la révision capturée :
- hauteur d'appui (enfoncé ou flottant) ;
- houppier contre façade : remplacement par le petit arbre, sinon déplacement, sinon retrait ;
- porte dégagée (critique) et chevauchements : déplacement le long de la rue, sinon retrait ;
- exposition ;
- matériau absent ;
- erreur de rendu ;
- budget de triangles.

Correction et choix de la version :
- Chaque constat corrigeable devient une opération sur la seule entité concernée.
- Une revue ne corrige jamais une vue périmée : si la tête a bougé depuis la capture, elle ne corrige rien.
- Trois itérations. La dernière ne corrige rien (une correction ne serait pas vérifiée) : elle compare les scores (critique 10, majeur 4, mineur 1) et revient à la meilleure itération par `diff_operations`.
- Les constats restants sont publiés.
- Ensuite `play.validate` promeut la stable.

### 6. Mesure de performance (AT-13)
- Après la promotion : 3 passes de 60 s à 1920 × 1080 (DPR 1), après 10 s de chauffe, sur un chemin fixe.
- Le temps est mesuré sur l'horloge réelle. Sur une machine lente, les images sont moins nombreuses et plus longues ; c'est précisément ce qu'on mesure.
- Avant la mesure, tous les shaders et toutes les textures sont préchargés, y compris tous les niveaux de détail (`SceneRuntime.warmUp`, page de capture seulement : en mode jouer, il perturbait le rythme des premières images sous GL logiciel et faisait échouer les E2E M4 ; il a été retiré).
- Résultat :
  - par passe : FPS moyen, p50, p95, p99, 1 % bas, image maximale ;
  - profil : GPU (chaîne WebGL), navigateur, threads, mémoire, viewport ;
  - poids chargé.
- Verdict « cible atteinte » seulement si la moyenne ≥ 30 **et** le 1 % bas ≥ 24 dans **toutes** les passes, à 1080p.

### 7. Runtime
- Les matériaux `wf/<nom>` de chaque GLB sont remplacés par ceux de la bibliothèque partagée. Les matériaux de repli restent dans chaque GLB, qui reste donc lisible seul. Les noms inconnus sont rapportés.
- Les nœuds `wf_lod_max_m` deviennent un `THREE.LOD`.
- Ciel : HDR (`HDRLoader`) en fond et en éclairage par l'environnement. Soleil à l'intensité mesurée, brouillard à la couleur de l'horizon, `toneMappingExposure` repris de l'environnement.

## Conséquences
- Aucun binaire Blender ni navigateur sur le VPS. Sans agent connecté, un enrichissement se bloque explicitement ; il ne reste pas en file indéfiniment.
- Toute retouche d'un script change le hash du bundle : il faut une revue, mettre `APPROVED_BUNDLE_SHA256` à jour et bumper `GENERATOR_VERSION` si les sorties changent.
- La QA est déterministe et géométrique. Elle s'appuie sur les rapports du catalogue, et les captures en sont la preuve visuelle. La critique par un modèle de vision est M7 (D035).
- La cible de performance dépend du matériel : le verdict est rendu tel quel, avec le profil.
