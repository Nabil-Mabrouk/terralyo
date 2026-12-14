# ADR-terralyo-0006 — Adresse → lieu réel : sources IGN, repère local, cache, replis et provenance par champ (M6, accepté, 2026-12-13)

## Contexte
La gate M6 (docs/09-roadmap-acceptance.md) demande :
- une fixture hors ligne ;
- une adresse réelle issue d'une source autorisée ;
- un CRS et une origine exacts ;
- les emprises ;
- une classification par source ;
- un repli et l'attribution.

**AT-02** précise : fixture géographique à source contrôlée, choix explicite en cas d'adresse ambiguë, provenance par champ, et test réel séparé.

Les règles V2 interdisent le scraping non autorisé et exigent de distinguer la fidélité du photoréalisme. Le mode runtime reste LOCAL_ONLY avec un plafond externe à 0 : M6 n'utilise aucune IA.

## Décisions

### 1. Sources : IGN Géoplateforme seulement, sous Licence Ouverte 2.0
| source_id | Service | Usage | Débit publié |
|---|---|---|---|
| `ign-geocodage` | `data.geopf.fr/geocodage/search` (BAN) | candidats d'adresse | 50 req/s |
| `ign-bdtopo` | `data.geopf.fr/wfs/ows`, `BDTOPO_V3:batiment` et `BDTOPO_V3:troncon_de_route` | emprises, hauteurs, voies | 30 req/s |
| `ign-rgealti` | `data.geopf.fr/altimetrie/1.0/calcul/alti/rest/elevation.json` | relief | 5 req/s |

- **Licence.** La Licence Ouverte 2.0 (etalab-2.0) autorise la réutilisation, l'œuvre dérivée et l'usage commercial. Elle impose de citer le concédant et la date de dernière mise à jour. L'attribution est donc une donnée du monde (décision 6), pas une simple mention dans l'interface.
- **Point saisi à la main.** `manual-point` est une source à part entière. Si le géocodeur est indisponible, l'utilisateur peut saisir une longitude et une latitude ; la provenance l'indique.
- **RGE ALTI.** Sa production est arrêtée depuis 2024. L'attribution l'affiche telle quelle (« 2024, production arrêtée »).

### 2. Un seul chemin sortant : `geo/fetch.py`
- HTTPS uniquement, vers l'hôte autorisé `data.geopf.fr` seulement.
- Avant chaque appel, le nom DNS doit résoudre vers des adresses IP publiques (garde contre le SSRF et le DNS rebinding).
- Aucune redirection suivie. Taille de réponse plafonnée à 15 Mo. Délai de 20 s.
- Rythme par source réglé à la moitié du débit publié.
- 2 nouvelles tentatives au plus, sur 429 et 5xx, en respectant `Retry-After` (10 s au maximum).
- Toute erreur devient `GeoUnavailable(source_id, reason, retryable)` : jamais de résultat inventé.
- `WF_GEO_NETWORK=false` coupe tout appel sortant ; la création d'un lieu réel répond alors 503.
- Géocodage limité à 20 appels par minute et par tenant.

### 3. Choix explicite du point, sans présélection
- `POST /api/wf/v1/geocode` renvoie les candidats BAN : libellé, précision (adresse, voie, lieu-dit, commune), score, contexte, et un indicateur `covered` (zone couverte).
- Le résultat porte toujours `must_choose: true`. L'interface ne présélectionne aucun candidat.
- Le résultat est marqué ambigu si le meilleur score est inférieur à 0,6, si le type est vague, ou si deux scores sont à moins de 0,05 l'un de l'autre.
- `POST /worlds` avec `mode: "address"` exige un point choisi et un `source_id`. Le rayon va de 10 à 100 m (D030 : « AOI limitée »). Un point hors zone couverte répond 422 `outside_coverage`.

### 4. Repère : Lambert-93 et repère local métrique
- Les calculs se font en EPSG:2154 (Lambert-93), via `pyproj`. La couverture est la zone d'usage de l'EPSG, et un aller-retour de reprojection est vérifié.
- **AOI.** Carré centré sur le point, de côté 2 × (rayon + 10 m de marge). La marge évite que les bâtiments soient coupés au bord de la zone jouable.
- **Repère local.** Origine (E0, N0, H0) au point choisi, H0 étant l'altitude du relief à l'origine (NGF-IGN69). X = E − E0 ; Z = −(N − N0), donc le nord est vers −Z ; Y = H − H0.
- Le monde stocke `aoi` avec le CRS, l'origine, la bbox et le rayon : la transformation inverse est toujours possible.

### 5. Acquisition : descripteur canonique, cache par contenu, journal
- Chaque requête est décrite par un descripteur : source, couche, bbox, CRS, format et paramètres. Sa clé de cache est le hash canonique du descripteur et d'`ACQUIRE_VERSION`.
- La réponse est stockée comme blob CAS JSON. Une ligne `wf_geo_acquisitions` enregistre la source, la requête, le hash, le nombre d'objets, la date source et le statut. La table est unique sur (tenant, clé de cache).
- Un même lieu redemandé réutilise le cache, sans nouvel appel IGN. Le blob est accordé au monde par l'ACL.
- **WFS.** `SORTBY=cleabs`, pages de 500 objets. Au-delà de 3000 objets, la requête est refusée (`geo_data_unusable`) : on ne tronque pas en silence.
- **Relief.** Grille d'au plus 70 × 70 points, d'un pas d'au moins 2 m, envoyée en GET par paquets de 250 points. Le POST expire, et un GET de plus de 8 ko environ renvoie 414. La valeur −99999 signifie « pas de donnée ».

### 6. Construction : DAG de tâches, révisions visibles, sans Blender
DAG `geo.*`, exécuté par le worker CPU :
1. `fetch_relief`, `fetch_buildings` et `fetch_roads`, en parallèle ;
2. `terrain` ;
3. `roads` ;
4. `buildings` ;
5. `provenance` ;
6. `playable` ;
7. `play.validate`.

Chaque étape commit une révision. Le studio voit donc le lieu se construire : relief, puis voies, bâtiments, provenance et point d'apparition.

- **Terrain.** Maillage de la grille. Les trous de données sont comblés par les voisins et comptés comme « dérivés ».
- **Voies.** Les tronçons fictifs et les tunnels (niveau < 0) sont exclus. Les surfaces sont rendues disjointes par ordre d'importance, puis drapées sur les triangles du terrain (STRtree). Les ponts sont signalés.
  - Largeur : `largeur_de_chaussee` est *mesurée* ; sinon, la valeur par défaut de la classe de route est *estimée*.
- **Bâtiments.** Les emprises sont découpées à l'AOI, simplifiées à 5 cm, et celles de moins de 2 m² sont écartées. Les bâtiments « En projet » sont exclus.
  - Murs enfoncés de 0,6 m dans le terrain, toit plat triangulé par Delaunay contraint (`shapely`).
  - Hauteur : `hauteur` est *mesurée* ; `altitude_maximale_toit − altitude_minimale_sol` est *dérivée* ; nombre d'étages × 3 m est *estimé* ; 6 m par défaut est *estimé*.
- **Identifiants stables.** `bati-<cleabs[-12:]>` et `voie-<cleabs[-12:]>` : un même objet IGN garde le même ID d'un monde ou d'une reconstruction à l'autre.
- **Catalogue.** Chaque GLB est publié sous `<entité>-<hash8>@1.0.0`, avec le générateur `terralyo.geo@1.0.0`.
- **Pas de Blender.** Les volumes sont des données mesurées extrudées, sans habillage. L'enrichissement M5 (`POST …/enrich`) est refusé sur un lieu réel (422 `not_available_for_real_place`) : il remplacerait les emprises réelles par le village fictif.

### 6 bis. Habillage des bâtiments réels (D032) : `geo.detail`, sur le serveur, sans Blender
Une étape `geo.detail` (« Toits, matériaux et ouvertures ») suit l'extrusion. Elle remplace l'actif de chaque bâtiment par une version habillée `<entité>-d<hash8>@1.0.0`, générateur `terralyo.geo.detail@1.0.0`. Elle tourne sur le worker CPU du serveur, donc aussi en production sans agent.
- **Hauteur de toiture.** Elle vaut `altitude_maximale_toit − altitude_minimale_toit`. Si l'altitude de gouttière manque, elle vaut `altitude_maximale_toit − (altitude_minimale_sol + hauteur)`, car la BD TOPO mesure `hauteur` du sol à la gouttière (vérifié sur les données du Capitole). Elle est classée *dérivée*. Sous 0,8 m, le toit est plat (*dérivé*). Si la donnée manque, le toit est plat et la hauteur *inconnue*.
  - La hauteur est plafonnée par une pente de 60° (cheminée ou erreur). La valeur mesurée reste dans la provenance.
- **Forme du toit.** Elle n'est pas mesurée : on suppose une croupe (*estimée*). La surface vaut gouttière + hauteur × min(1, d / d_max), où d est la distance au contour, cours comprises : un faîtage pour un bloc allongé, une pyramide pour un carré.
  - Elle est construite par une triangulation de Delaunay d'une grille d'échantillons, découpée exactement à l'emprise, sans trou ni recouvrement.
  - Un bâtiment coupé au bord de la zone garde les pentes de son emprise complète. Son mur sur la coupe monte jusqu'au profil du toit.
- **Matériaux.** Ce sont les codes des fichiers fonciers (DGFiP) que l'IGN apparie dans la BD TOPO.
  - Murs : 1 pierre, 2 meulière, 3 béton, 4 briques, 5 aggloméré, 6 bois, 9 autres.
  - Toits : 1 tuiles, 2 ardoises, 3 zinc ou aluminium, 4 béton, 9 autres.
  - Deux chiffres décrivent deux matériaux ; le premier est dessiné.
  - Un code présent est *mesuré*. Les codes ne sont renseignés que pour les logements : un code vide ou à 0 est *inconnu* et dessiné en teinte neutre, jamais deviné (au Capitole, 10 bâtiments sur 20).
- **Ouvertures.** Le nombre d'étages vient de la BD TOPO (*mesuré*, sinon gouttière ÷ 3 m, *estimé*).
  - Les fenêtres sont posées tous les 3 m et à chaque étage. Leur disposition est *fictive*.
  - Le rez-de-chaussée est vitré quand l'usage est « Commercial et services ».
  - Pas de fenêtre sur un mur mitoyen (une emprise voisine à moins de 0,5 m derrière lui, *dérivé*), ni sur un mur coupé au bord de la zone.
- **Volumes simplifiés.** Pour les natures qui ne sont pas des immeubles à étages (tour ou donjon, monument, arène, église, silo…), la source ne donne que l'emprise et la hauteur. Ces objets restent des volumes simplifiés : pas d'étages ni de fenêtres inventés, façade *inconnue*, emprises emboîtées signalées. Exemple : la tour Eiffel est décrite en 4 emprises emboîtées de 41,9 à 286,4 m.
- **Rendu.** Les matériaux portent les noms `wf/<nom>` de la bibliothèque PBR M5, avec une couleur de repli dans chaque GLB. Les UV sont métriques ; l'attribut `TEXCOORD_0` est ajouté à l'encodeur GLB en option, sans changer les actifs existants.
  - Si le tenant a déjà produit une bibliothèque (M5, agent Blender), elle est réutilisée et liée à l'environnement. Sinon, les couleurs de repli s'appliquent.
- **Choix d'écarter Blender.** Blender sur l'agent du PC aurait demandé un agent connecté pour chaque lieu réel, alors que les données suffisent à un générateur déterministe côté serveur. Les façades photoréalistes restent hors de portée sans relevé.

### 6 ter. Sol en photographie aérienne (BD ORTHO, 2026-12-14)
- Quatrième acquisition parallèle `fetch_ortho` : WMS-Raster de la Géoplateforme
  (`/wms-r/wms`, couche `HR.ORTHOIMAGERY.ORTHOPHOTOS`, EPSG:2154, JPEG), sur la
  même emprise que la zone, 0,20 m par pixel, au plus 2048 px de côté. Source
  `ign-bdortho` ajoutée au registre (Licence Ouverte 2.0, attribution
  « IGN — BD ORTHO® 20 cm ») ; même chemin HTTP sortant (hôte unique, sans
  redirection, taille plafonnée à 8 Mo), même cache par descripteur ; le blob
  est stocké en `image/jpeg`.
- Le WMS répond ses erreurs en XML avec HTTP 200 : seule une réponse encadrée
  par les marqueurs JPEG est acceptée.
- L'image est embarquée dans le GLB du terrain (`baseColorTexture`, UV nord en
  haut calculées depuis l'emprise projetée) : l'actif reste autonome, exportable
  sans le studio. Champ de provenance `ground_appearance` : `observed`.
- Sur la photo, la chaussée réelle est visible : les voies BD TOPO restent des
  entités (sélection, navigation) mais deviennent un voile translucide
  (`alphaMode: BLEND`, alpha 0,22).
- Repli : service indisponible ou image invalide → sol uni, `ground_appearance`
  `unknown`, couche listée dans `unavailable` ; le monde reste construit.
- Limites : ombres, véhicules et passants du jour de la prise de vue ; photo non
  « vraie ortho » : les bâtiments hauts y sont inclinés et leur toit peut
  déborder sur le sol voisin ; date de prise de vue non renvoyée par le service.
  Aucune IA : c'est une donnée réelle, gratuite.

### 6 quater. Places recentrées, rayon jusqu'à 200 m (2026-12-14)
- Pour une place, la BAN renvoie un point de type « voie » posé quelque part sur
  la chaussée : 99 à 121 m de l'Arc de Triomphe pour la place Charles de Gaulle,
  environ 180 m du centre pour la Concorde.
- Au géocodage, un candidat « voie » dont le nom commence par place, placette,
  parvis, esplanade, rond-point, square ou carrefour est recentré (au plus deux
  par recherche) :
  - la voie nommée BD TOPO (`voie_nommee`) de même identifiant BAN est cherchée
    à 300 m autour du point ;
  - les sections `troncon_de_route` de nature « Rond-point » qui la touchent
    (5 m) sont ajoutées par une requête filtrée (`CQL_FILTER`). Raison : un
    anneau n'est souvent nommé qu'en partie, comme l'Étoile, nommée seulement
    dans le 16e ; l'anneau entier donne le centre, à moins d'un mètre de l'Arc ;
  - le point devient le centre de l'emprise (`source_id` `ign-bdtopo`,
    précision « place », distance au point BAN affichée) ;
  - un rayon est proposé : demi-emprise + 50 m (chaussée et premières façades),
    arrondi à 5 m, entre 30 et 200 m.
- En cas d'échec (service, géométrie absente), le point BAN est gardé avec sa
  mention « vérifier le point ».
- Rayon maximal porté de 100 à 200 m (carré de 420 m). Mesuré sur l'Étoile à
  200 m : 72 s, dont 52 s pour le relief, 151 bâtiments, 122 voies, photo de
  673 Ko. La grille de relief reste plafonnée à 70 × 70 (pas de 6 m) et la photo
  à 2048 px (0,21 m par pixel).

### 6 quinquies. Toits en photographie aérienne, inclinaison mesurée (2026-12-14)
- La BD ORTHO est une orthophoto du sol, pas une « vraie ortho » : un toit à la
  hauteur h y apparaît décalé d'environ k·h. Sur une zone de quelques centaines de
  mètres, k (mètres de décalage par mètre de hauteur) est à peu près constant.
- Mesure de k sur la photo elle-même (`geo/imagery.py`) :
  - on échantillonne les pieds des façades libres (ni mitoyennes ni coupées au
    bord), tous les 0,5 m, pour les bâtiments d'au moins 4 m ;
  - pour chaque k candidat (grille de ±0,6 m/m au pas de 0,02, puis affinage au
    pas de 0,002), on mesure l'intensité moyenne des contours de l'image sous ces
    points relevés de k·h ;
  - le meilleur k n'est retenu que s'il dépasse k = 0 de 3 % au moins, avec au
    moins 200 points. Sinon l'inclinaison est déclarée non mesurable et prise
    nulle, et la provenance le dit.
  - Mesuré au Capitole : 0,25 m/m vers le nord (14°), sur 5 412 points, contours
    renforcés de 23 %. À l'Étoile, la photo est quasi verticale (k ≈ 0).
- Chaque toit, sauf les volumes simplifiés, reçoit son propre extrait de la photo
  (JPEG, 512 px au plus), pris à l'endroit où le toit apparaît. Chaque sommet du
  toit est décalé de k fois sa hauteur, pans compris. Matériau `geo-roof-photo`,
  provenance `roof_appearance` *observée*, avec le k appliqué. Les codes de
  matériaux des fichiers fonciers restent dans la provenance.
- Dépendances ajoutées (`requirements.domain.txt`) : `pillow==13.0.0`, et
  `numpy==2.5.5`, déjà présent avec shapely, désormais déclaré.
- Limites : un seul k pour la zone. Une mosaïque de plusieurs clichés peut laisser
  des toits décalés. Les façades restent des teintes, pas des photos.

### 6 sexies. Rendu stylisé : tracé mesuré, habillage de jeu (2026-12-14)
- **Choix à la création.** `create-world` reçoit `style` : `stylized` (par défaut)
  ou `photo` (rendu fidèle des § 6 ter et 6 quinquies). Les mondes antérieurs, sans
  ce champ, restent en `photo`. Le style figure dans la provenance du monde
  (`render_style`).
- **Principe.** Les données réelles donnent le tracé : emprises, hauteurs, étages,
  murs mitoyens, voies, arbres. Le rendu est celui d'un jeu (palette, kit de
  pièces). Tout ce qui relève du jeu est marqué *fictif* ou *dérivé*.
- **Sol** (`geo/stylize.py`) : texture PNG à aplats, 25 cm/px. Chaussées et chemins
  sont tracés d'après la BD TOPO, avec bordures. Les pelouses viennent de la photo
  (indice de vert), hors couronnes d'arbres. Les trottoirs prennent le reste.
  Provenance `ground_appearance` *dérivée*.
- **Arbres** (`geo/trees.py`, étape `geo.vegetation`) : hauteurs de canopée du
  LiDAR HD (MNH 50 cm, WMS IGN, float32). Recherche des sommets locaux hors
  bâtiments, couronne par zone d'influence. Position et hauteur *observées*, rayon
  de couronne *dérivé*, forme *estimée*. Arbres sans collision. Sans LiDAR : pas
  d'arbre, et la provenance le dit.
- **Façades** (`geo/facade.py`) : un kit de pièces est modélisé une fois avec le
  Blender épinglé (`tools/blender/stylized_kit.py`, hors du bundle d'exécution
  approuvé) : fenêtre, fenêtre à volets, porte-fenêtre à garde-corps, porte,
  vitrine à store, corniche, bandeau. Le GLB produit
  (`geo/kit/stylized-kit.glb`, son rapport et son empreinte SHA-256) est commité :
  la construction d'un lieu n'exécute jamais Blender.
  - Le serveur copie les pièces sur chaque mur libre : une travée de 3 m par étage,
    vitrines au rez-de-chaussée commercial, une porte sur le plus long mur libre,
    bandeau et corniche. Garde-corps aux 2ᵉ et 5ᵉ étages des immeubles de 4 niveaux
    et plus.
  - Les faces collées au mur sont retirées. Plafond de 12 000 triangles de pièces
    par bâtiment : au-delà, fenêtres simples.
  - Couleurs : le code de matériau des murs (fichiers fonciers) quand il existe,
    sinon une palette régionale (ocres au sud de N = 6 450 000 en Lambert-93, pierre
    crème au nord). La teinte est tirée de l'identifiant BD TOPO, donc stable.
  - Provenance `facade` *fictive* : elle cite le kit et la palette.
- **Toits** : couleur de jeu (tuiles, ardoises, zinc, toit plat). Elle vient du code
  de toiture des fichiers fonciers, sinon de la couleur médiane du toit sur la photo
  (avec l'inclinaison mesurée), sinon d'un défaut régional. Provenance
  `roof_appearance` *dérivée*, ou *fictive* pour le défaut.
- **Cache.** Les paramètres de chaque bâtiment incluent le style, l'empreinte du
  kit et la version de l'assembleur (`FACADE_VERSION`). `DETAIL_VERSION` passe à
  1.2.0.
- **Limites.**
  - La disposition des ouvertures ne correspond pas aux vraies façades. Un
    monument à usage commercial reçoit des vitrines.
  - La photo peut être ancienne (ex. tribunes des JO 2024 à la Concorde), ce qui
    influe sur les pelouses et les couleurs de toits.
  - Une capitale dense à 200 m de rayon peut dépasser un million de triangles.

### 7. Provenance par champ, nouvelle opération `provenance.set`
- **Classes.** Chaque champ porte une classe : `observed` (mesuré), `derived` (dérivé), `estimated` (estimé), `fictional` (fictif) ou `unknown` (inconnu), avec la source et la date de mise à jour.
- **Composant `provenance` des entités.** Il couvre l'emprise, la hauteur, l'altitude de base, la hauteur et la forme du toit, les matériaux des murs et du toit, les étages et la façade (disposition fictive).
- **Provenance du monde.** Elle passe par une nouvelle opération de révision, `provenance.set`, ajoutée au schéma `event.schema.json` et aux deux réducteurs Python et TypeScript, qui restent identiques. Elle contient :
  - le mode et l'AOI ;
  - les sources utilisées et indisponibles ;
  - une ligne d'attribution par source avec sa date la plus récente ;
  - le décompte par classe ;
  - les limites de fidélité.
- **Studio.** La légende des classes est affichée, ainsi que la provenance champ par champ dans l'inspecteur.

### 8. Replis : explicites et bornés
| Échec | Comportement |
|---|---|
| Géocodeur indisponible | 503 `geo_unavailable`, saisie manuelle du point proposée |
| Relief indisponible après les tentatives | terrain plat à l'altitude médiane du sol BD TOPO, classé « estimé », source listée comme indisponible |
| Bâtiments ou voies indisponibles | tâche en échec, retentée si l'erreur est transitoire ; sinon 503 `geo_unavailable`, aucun monde partiel promu |
| Trop d'objets, données inexploitables | 422 `geo_data_unusable` |

### 9. Gate jouable : hauteurs exactes sur le maillage
- Sur un terrain réel en pente, la boîte englobante (AABB) d'un maillage ne dit pas où se trouve le sol. La gate `play.validate` lit donc les triangles de nos propres GLB (`read_triangles`) près du spawn, et calcule la hauteur exacte par rayon vertical (`height_at`).
- Elle vérifie 9 points de la capsule : le centre et 8 points sur le rayon du joueur. Un point plus haut que le sol de plus d'une marche bloque la gate.
- Le spawn est placé sur le point de voie libre le plus proche, sinon à l'origine, sinon par recherche en spirale. Il n'est jamais à moins de 0,8 m d'un bâtiment.
- Un lieu réel n'a pas d'interactions : le spawn porte `play.require_interactions: false` (mode exploration).

### 10. Dépendances
- `pyproj==3.8.0` (MIT) et `shapely==2.2.0` (BSD-3), qui apporte `numpy`, sont ajoutées à `requirements.domain.txt`. Elles sont en roues binaires, sans compilation dans l'image. Rien n'est ajouté à `requirements.txt` ni au Dockerfile du châssis.
- Migration `0006_wf` : colonne `wf_worlds.aoi` et table `wf_geo_acquisitions`.

## Conséquences
- Un lieu réel est fidèle en volumes, en hauteurs de toit et en relief, mais pas photoréaliste. Les matériaux ne sont connus que pour les logements. Les fenêtres sont disposées sans relevé des façades. Lucarnes, cheminées et terrasses ne sont pas modélisées. L'interface le dit.
- Seule la France métropolitaine est couverte (EPSG:2154). Une autre région demanderait de nouvelles sources et un nouvel ADR.
- La production appelle `data.geopf.fr` depuis le VPS. C'est un service public gratuit, sans clé, sous licence ouverte, et donc sans dépense annexe.
- Les tests restent hors ligne par défaut (fixture IGN synthétique). Le test réel est opt-in : `WF_GEO_LIVE=1` pour pytest, `E2E_GEO_LIVE=1` pour Playwright. Il ne vise que des lieux publics.
