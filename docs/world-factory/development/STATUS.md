# État du développement — terralyo (World Factory sur châssis GitSky)

- Jalon courant : **M7 en cours : D033 et D034 livrés et déployés (424fbea), D035 à faire**. Un prompt devient un brief validé (interprète local gratuit, ou modèle du llm-proxy sous plafond), qui pilote le générateur de village ; ce qui n'est pas pris en charge est listé. M6 livré et déployé.
- Mode runtime : LOCAL_ONLY par défaut. Modèles payants seulement via le llm-proxy de la flotte, sur autorisation explicite avec un plafond par monde (au plus 2 USD), un plafond du tenant (10 USD) et le budget du jeton du proxy. Aucune clé dans le dépôt.
- Adaptations au châssis : [ADR-terralyo-0001](ADR-terralyo-0001-chassis.md). Les règles du châssis (`AGENTS.md`, `MODULES.md` racine) priment.
- Accès : studio `/studio` derrière connexion, `WF_MIN_ROLE=admin`.

## Journal des sessions

### 2026-12-14 (suite 5) — Claude Code (Opus 5.5) — M6 : rendu stylisé d'un lieu réel — statut : livré en local, non commité
**Livré** (décision : [ADR-terralyo-0006 § 6 sexies](ADR-terralyo-0006-m6-address-real-place.md))
- Choix du rendu à la création : « Stylisé (jeu) », par défaut, ou « Photo aérienne ».
- Sol stylisé tracé d'après la BD TOPO, avec pelouses repérées sur la photo.
- Arbres mesurés par le LiDAR HD (nouvelle source `ign-lidarhd`, étape
  `geo.vegetation`).
- Façades assemblées depuis un kit modélisé avec Blender 4.5.17 (script de
  développement `tools/blender/stylized_kit.py`, GLB commité dans `geo/kit/`).
- Couleurs régionales ; toits colorés d'après le cadastre ou la photo.

**Vérifié**
- `pytest tests` : 141 passés, 4 ignorés. Nouveaux tests :
  - monde stylisé de bout en bout ;
  - classes du sol ;
  - repli sans LiDAR ;
  - kit (pièces devant le mur, faces tournées vers l'extérieur).
- Réel, Capitole, rayon 80 m : 55 bâtiments habillés, 38 toits « tuiles », 89 arbres,
  étape de détail en 6,7 s.
- E2E réels `m6-square` (Étoile, stylisé) et `m6-stylized-street` (Capitole, vue de
  la rue) passés. Captures :
  - `evidence/M6/capitole-stylized.png` ;
  - `evidence/M6/capitole-street.png` ;
  - `evidence/M6/stylized-facades.png` (rendu Blender du kit assemblé) ;
  - `evidence/M6/stylized-kit.png`.

**Limites**
- Disposition des ouvertures fictive : un monument à usage commercial reçoit des
  vitrines.
- Arbres sans collision.
- Photo parfois ancienne (JO 2024 à la Concorde).
- Poids en triangles élevé pour une capitale à 200 m.
- Pas encore d'éclairage précalculé ni de vie ambiante (passants, voitures).

### 2026-12-14 (suite 4) — Claude Code (Opus 5.5) — M6 : toits en photographie aérienne — statut : livré, commité (b6bc5c4) et poussé ; déploiement à confirmer en production (toits en photo)
**Livré** (décision : [ADR-terralyo-0006 § 6 quinquies](ADR-terralyo-0006-m6-address-real-place.md))
- `geo/imagery.py` mesure l'inclinaison de la prise de vue sur la photo (alignement
  des contours des toits), puis découpe un extrait de photo par toit, à l'endroit où
  il apparaît.
- L'étape `geo.detail` (version 1.1.0) dépend de `fetch_ortho`. Les toits sont
  texturés et la provenance `roof_appearance` indique le décalage appliqué.
- Dépendances : `pillow==13.0.0`, `numpy==2.5.5` (versions Linux disponibles pour
  l'image).

**Vérifié**
- `pytest tests` : 137 passés, 4 ignorés. Nouveau test : sur une photo de synthèse
  décalée, l'inclinaison est retrouvée à 0,02 près ; repli quand elle n'est pas
  mesurable.
- Réel, Capitole, rayon 100 m : inclinaison de 14° mesurée, 103 toits sur 105 en
  photo, étape de détail en 9 s.
- E2E réels `m6-address` et `m6-square` passés ; capture
  `evidence/M6/capitole-live.png` (toits de tuiles réels).

### 2026-12-14 (suite 3) — Claude Code (Opus 5.5) — M6 : places recentrées, rayon jusqu'à 200 m — statut : livré, commité (45292e0) et déployé
**Livré** (décision : [ADR-terralyo-0006 § 6 quater](ADR-terralyo-0006-m6-address-real-place.md))
- Géocodage : une place est recentrée sur sa géométrie BD TOPO (voie nommée de même
  identifiant BAN, plus l'anneau « Rond-point » qui la touche) ; un rayon adapté est
  proposé et appliqué au choix du candidat.
- Rayon maximal : 200 m (schéma `create-world`, réglage, curseur du studio).

**Vérifié**
- `pytest tests` : 136 passés, 4 ignorés (3 nouveaux : place recentrée, anneau
  partiellement nommé, repli sur le point BAN).
- Réel : place Charles de Gaulle recentrée à moins d'un mètre de l'Arc (le point BAN
  était à 121 m) ; construction à 200 m : 72 s, 151 bâtiments.
- E2E réel `m6-square` (opt-in `E2E_GEO_LIVE=1`) : passé ; captures
  `evidence/M6/square-chosen.png`, `evidence/M6/etoile-live.png`.

**Limites** : pas encore de déplacement du point sur une carte ; le relief (RGE ALTI)
domine le temps de construction des grandes zones.

### 2026-12-14 (suite 2) — Claude Code (Opus 5.5) — M6 : sol en photographie aérienne IGN — statut : livré, commité (1a98050) et déployé
**Livré** (décision : [ADR-terralyo-0006 § 6 ter](ADR-terralyo-0006-m6-address-real-place.md))
- Nouvelle étape `fetch_ortho` (BD ORTHO 20 cm, WMS-Raster Géoplateforme, Licence
  Ouverte 2.0) en parallèle des trois autres ; photo drapée sur le relief, embarquée
  dans le GLB du terrain (`generators/glb.py` sait maintenant écrire une texture et
  un `alphaMode`).
- Voies BD TOPO en voile translucide au-dessus de la photo ; opaques sans photo.
- Provenance `ground_appearance` (observé / inconnu), ligne d'attribution, limite
  « bâtiments hauts inclinés sur la photo » ; inspecteur : ligne « Sol ».
- Repli explicite : service en panne ou réponse XML → sol uni, couche dans
  `unavailable`.

**Vérifié**
- `pytest tests` : 133 passés, 4 ignorés (2 nouveaux cas : photo indisponible en
  HTTP 400 et en XML 200 ; le test principal vérifie la texture et le voile).
- Réel (`WF_GEO_LIVE=1`, Capitole, rayon 50 m) : 14 s, photo 600 px de 60 Ko
  téléchargée en 0,9 s.
- E2E `m6-address` réel : passé ; capture `evidence/M6/capitole-live.png`
  (pavage de la place et barnums du marché visibles).

**Limites** : photo du jour de prise de vue (ombres, voitures) ; toits et façades
encore non texturés par la photo (décalage des bâtiments hauts à traiter d'abord).

### 2026-12-14 (suite) — Claude Code (Opus 5.5) — D033–D034 (M7) — statut : livré, commité (424fbea) et déployé ; D035 à faire
**Livré** (décisions : [ADR-terralyo-0007](ADR-terralyo-0007-m7-agent-runtime.md))
- Registre de skills (D033, `planner/skills.py`, `GET /skills`) :
  - un manifeste par handler ;
  - un plan qui nomme un skill inconnu ou désactivé (`WF_DISABLED_SKILLS`) est refusé ;
  - seuls `agent.brief` et `diag.model` peuvent appeler un modèle payant.
- Prompt → brief → plan (D034) :
  - schéma `brief.schema.json`, également copié dans `contracts/web/` ;
  - étape `agent.brief`, puis le générateur de village paramétré (nombre de bâtiments, étages, toits, enduits, moment de la journée) ;
  - `unsupported` et `assumptions` affichés ;
  - le bloc M1 est inchangé sans `interpret`.
- Interprètes, tous via la passerelle budgétaire :
  - `local-rules/brief-fr@1` (mots-clés français, gratuit, par défaut) ;
  - `llm-proxy/<modèle>` (`response_format` en `json_schema`, au plus 2 réparations, puis repli local explicite si l'appel est refusé avant facturation).
- Adaptateur llm-proxy (`planner/proxy.py`) : modèles lus sur `/v1/models`, tarifs datés depuis `/v1/model/info`, budget du jeton via `/key/info`. Route `GET /ai/status`.
- Configuration : plafond par monde ≤ `WF_RUN_BUDGET_MAX` (2 USD), `WF_TENANT_BUDGET_CAP` passe de 0 à 10 USD.
- Studio :
  - sélecteur « Interprétation du prompt » : locale, modèle payant avec plafond, ou bloc de démonstration ;
  - panneau « Brief » : ce qui a été compris, l'interprète, les éléments non pris en charge, les hypothèses.

**Commandes réellement exécutées et résultats**
- `pytest tests/domain` : SQLite 131 passed, 4 skipped ; PostgreSQL local 133 passed, 2 skipped.
  - `test_m7.py` (13) couvre l'interpréteur local (lecture, bornes, liste de ce qu'il ne gère pas), le schéma, le générateur paramétré (bâtiments sans chevauchement, M1 inchangé) et les manifestes.
  - Il couvre aussi : skill désactivé, monde interprété en local, chemin payant sur un faux proxy (une réparation, 2 appels réglés au tarif publié), refus de budget du proxy puis repli local, modèle sans tarif jamais appelé, et boucle bornée à 3 appels.
  - Deux tests M3 à handlers synthétiques contournent explicitement le registre.
- E2E (pile locale réelle) : `m7-prompt.spec.ts` 1 passed (7 bâtiments de 5 étages, toits plats, brique et gris, coucher de soleil, « port » listé comme non pris en charge, 0 USD) ; `live-build.spec.ts` 3/3 (choix « Aucune » pour le bloc M1).
- Front : `tsc` OK, `npm run build` OK, `npm run test` 182/185 (les 3 échecs châssis connus).
- Preuves : `evidence/M7/prompt-local.png`, `evidence/M7/brief-world.png`.

**Limites**
- Chemin payant non testé contre le vrai proxy : ce poste ne joint pas le réseau interne du serveur. À vérifier en production avec « Interprétation du prompt », où l'accès à `/v1/model/info` décide si les modèles sont tarifés.
- MODIFY par modèle, critique visuelle (D035) et cache des briefs : à faire.
- Le générateur ne crée pas de nouveaux types d'objets : un port, une tour ou des arbres restent « non pris en charge ».
- L'enrichissement Blender d'un monde interprété n'a pas été testé.

### 2026-12-14 — Claude Code (Opus 5.5) — M6 : volumes simplifiés honnêtes (tours, monuments) — statut : livré, commité (d03e826) et déployé
**Constat de l'utilisateur.** La tour Eiffel ressemblait à une pile de cuves. La BD TOPO décrit la tour en 4 emprises emboîtées « Tour, donjon » de 41,9 m, 62 m, 116,4 m et 286,4 m de haut, sans forme 3D. `geo.detail` les traitait comme des immeubles : étages inventés (jusqu'à 95 niveaux de fenêtres), façade et toit.

**Livré**
- Les natures BD TOPO dont la forme n'est pas un immeuble à étages (`SIMPLIFIED_NATURES` : tour/donjon, monument, arc de triomphe, arène, silo, moulin, fort, tribune, église, chapelle, serre) deviennent des « volumes simplifiés » :
  - sans étages, fenêtres ni vitrines ;
  - façade classée *inconnue*, avec le motif « forme réelle non décrite par la source » ;
  - emprises emboîtées d'une même structure signalées ;
  - libellé « <nature> — volume simplifié ».
- La provenance du monde gagne une limite explicite (exemple : la tour Eiffel) et un compte `detail.simplified`.
- L'inspecteur affiche la ligne « Forme : volume simplifié ».

**Commandes réellement exécutées et résultats**
- `pytest tests/domain` (SQLite) : 118 passed, 4 skipped. `test_m6.py` passe à 31 tests, dont `test_towers_and_monuments_stay_honest_simplified_volumes`.
- Données IGN réelles autour de la tour Eiffel (rayon de 50 m), fonctions de construction seules : 4 volumes simplifiés sans étages ; le bâtiment voisin reste un bâtiment ordinaire.
- `tsc --noEmit` OK.

**Limites**
- La tour reste une pile de blocs pleins : aucune source ouverte utilisée ne décrit sa forme. Une forme reconnaissable demanderait :
  - un générateur paramétrique par type de monument ;
  - ou un modèle importé sous licence vérifiée ;
  - ou l'assemblage par l'agent IA (M7).
- Hors France métropolitaine (exemple : le Colisée), un lieu réel est refusé : il faudrait une autre source (OpenStreetMap, ODbL) et un ADR.

### 2026-12-13 (suite 3) — Claude Code (Opus 5.5) — D032 (M6) : habillage des bâtiments réels — statut : livré, commité (9696c3f) et déployé
**Livré** (décisions : [ADR-terralyo-0006](ADR-terralyo-0006-m6-address-real-place.md), section 6 bis)
- Étape `geo.detail` (« Toits, matériaux et ouvertures », `app/domain/worldfactory/geo/detail.py`) entre l'extrusion et la provenance. Le DAG passe à 10 tâches.
  - Toits à la hauteur mesurée par l'IGN (*dérivée*), en croupe supposée (*estimée*), plats sous 0,8 m.
  - Matériaux des murs et des toits tirés des codes des fichiers fonciers (*mesurés*), sinon *inconnus* et en teinte neutre.
  - Fenêtres par étage et vitrines pour les commerces (*fictives*) ; murs mitoyens aveugles.
- Bâtiments coupés au bord de la zone : pentes de l'emprise complète, mur de coupe fermé jusqu'au toit.
- Bibliothèque PBR M5 réutilisée si le tenant en a une ; UV métriques (`TEXCOORD_0` optionnel dans l'encodeur GLB).
- Studio : inspecteur (toit, murs, couverture, mitoyenneté), libellés des nouveaux champs de provenance, texte de création mis à jour.

**Commandes réellement exécutées et résultats**
- `pytest tests/domain` : SQLite 117 passed, 4 skipped ; PostgreSQL local 119 passed, 2 skipped (sans `WF_BLENDER_PATH` dans ce shell, la calibration Blender est sautée).
  - `test_m6.py` (30) ajoute : codes de matériaux, croupe (faîtage à 13,0 m pour 3 m de toiture, surface couverte exacte), toit plat, murs mitoyens sans fenêtre, UV, bâtiment coupé.
  - La fixture gagne un bâtiment avec toit et matériaux, et un bâtiment mitoyen.
- Test réel opt-in (Capitole, IGN réel) : 1 passed en 59 s, dont 31 s pour l'altimétrie IGN.
  - 20 bâtiments ; hauteurs de toiture : 20 dérivées.
  - Matériaux des murs et des toits : 10 mesurés, 10 inconnus.
  - Étages : 19 mesurés, 1 estimé ; 69 murs mitoyens ; étape d'habillage en 1,2 s.
- E2E `E2E_GEO_LIVE=1 … m6-address.spec.ts` : 1 passed. L'inspecteur montre « à pans », « Hauteur de toiture » et « Matériau des murs ».
- Front : `npm run typecheck` OK, `npm run build` OK, `npm run test` 182/185 (les 3 échecs châssis connus de `App.test.tsx`).
- Preuves `evidence/M6/` : `capitole-live.png` (briques et tuiles, fenêtres, vitrines), `capitole-inspector.png` et `live-capitole.json` sont régénérés.

**Correctifs**
- Un bâtiment coupé à 1 m du bord voyait sa toiture plafonnée à 0,9 m, et le message montrait la valeur plafonnée comme mesurée. Les pentes sont désormais calculées sur l'emprise complète, et la valeur mesurée est conservée.

**Limites**
- Forme des toits supposée : pas de lucarnes, cheminées, terrasses ni toits à deux pans distincts.
- Fenêtres sans relevé des façades. Matériaux inconnus pour les bâtiments sans logement.
- Sans bibliothèque PBR M5 pour le tenant (cas actuel de la production), les matériaux s'affichent en couleurs unies.

### 2026-12-13 (suite 2) — Claude Code (Opus 5.5) — D030–D031 et provenance de D032 (M6) — statut : livré, commité (3d6369e), D032 complété par l'entrée suivante
**Livré** (décisions : [ADR-terralyo-0006](ADR-terralyo-0006-m6-address-real-place.md), migration `0006_wf`)
- Correctif de l'agent M5 : `agent_requirements.txt` ne listait pas `jsonschema` ni `referencing`, que l'agent importe via `registry`. L'agent plantait sur un PC neuf. `test_requirements.py` suit désormais les imports `app.*` transitivement depuis `agent.py`.
- Géocodage (D030) : `POST /api/wf/v1/geocode` (IGN, BAN).
  - Candidats avec précision, contexte et zone couverte ; `must_choose` toujours vrai ; ambiguïté signalée.
  - Limite de 20 appels par minute et par tenant ; 503 `geo_unavailable` avec repli sur la saisie manuelle du point.
- Création `POST /worlds` en mode `address` : rayon de 10 à 100 m, AOI carrée en Lambert-93 avec 10 m de marge, `world.aoi` stocké. Le mode `transform` est refusé (M7).
- Ingestion (D031, `app/domain/worldfactory/geo/`) :
  - un seul chemin sortant (`fetch.py`) : HTTPS vers `data.geopf.fr`, garde DNS, sans redirection, taille et rythme bornés, 2 nouvelles tentatives ;
  - acquisitions en cache par contenu (blob CAS et table `wf_geo_acquisitions`), réutilisées pour un même lieu ;
  - BD TOPO bâtiments et voies (WFS paginé, 3000 objets au plus), RGE ALTI (grille ≤ 70 × 70, pas ≥ 2 m, GET par 250 points).
- Construction, DAG `geo.*` de 9 tâches, une révision par étape :
  - relief maillé, avec les trous comblés ;
  - voies drapées et rendues disjointes (fictives et tunnels exclus) ;
  - bâtiments extrudés (murs enfoncés, toit plat par Delaunay contraint) ;
  - provenance ;
  - point d'apparition sur la voie libre la plus proche ;
  - gate jouable.
  - Identifiants stables `bati-…` et `voie-…` tirés du `cleabs` IGN.
- Provenance (D032, partie livrée) :
  - classe par champ : mesuré, dérivé, estimé, fictif, inconnu ;
  - nouvelle opération de révision `provenance.set` dans le schéma et les deux réducteurs ;
  - attribution Licence Ouverte 2.0 : une ligne par source, avec sa date de mise à jour.
- Replis : relief indisponible → terrain plat estimé ; bâtiments ou voies indisponibles → échec explicite, sans monde partiel promu ; données inexploitables → 422.
- Gate jouable : hauteurs exactes par rayon vertical sur nos GLB (9 points de capsule) au lieu de la boîte englobante, indispensable en pente. Mode exploration (`require_interactions: false`).
- L'enrichissement Blender M5 est refusé sur un lieu réel (422) : il remplacerait les emprises réelles.
- Studio :
  - onglets « Monde imaginaire / Lieu réel » ;
  - recherche, candidats sans présélection, rayon, saisie manuelle de secours ;
  - panneau « Lieu réel » (AOI, CRS, altitude, attribution, légende, limites) ;
  - inspecteur avec la provenance de chaque champ ;
  - badge « lieu réel » dans la liste.

**Commandes réellement exécutées et résultats**
- `pytest tests/domain` :
  - SQLite : 111 passed, 4 skipped ;
  - PostgreSQL local avec Blender 4.5.17 réel : 114 passed, 1 skipped (le test réel opt-in) ;
  - `test_m6.py` (24) : géocodage, politique réseau et garde DNS, AOI et projection (Capitole BAN : E 574264,53, N 6279606,35), et fixture IGN synthétique hors ligne (pente de 4 % avec trous, 6 bâtiments, 4 voies). Il couvre aussi le monde de bout en bout, la réutilisation du cache, le repli du relief, l'échec des bâtiments, la validation de la création, le refus de l'enrichissement, l'isolation des tenants, la géométrie et la gate en pente.
- Test réel opt-in, `WF_GEO_LIVE=1 pytest tests/domain/test_m6_live.py`, sur la Place du Capitole (Toulouse), en passant par les vrais services IGN :
  - 1 passed, en 15,7 s puis 51,4 s selon la latence de l'IGN ;
  - 20 bâtiments, tous de hauteur mesurée ; 13 voies (12 largeurs mesurées, 1 estimée) ;
  - H0 143,11 m (NGF-IGN69), dénivelé de 2,08 m, 3721 points de relief ;
  - gate passée.
- `alembic` sur PostgreSQL vierge : upgrade head, downgrade du domaine vers `0005_wf` (colonne et table supprimées), puis upgrade ; `alembic -n domain check` : aucun écart.
- Front :
  - `npm run typecheck` OK, `npm run build` OK ;
  - `npm run test` : 181/184 (les mêmes 3 échecs châssis `App.test.tsx`) ;
  - tests du domaine 23/23, dont `provenance.set` sans aliasing.
- E2E, pile locale réelle (API, worker, Vite, PostgreSQL) et IGN réel : `E2E_GEO_LIVE=1 npx playwright test tests/m6-address.spec.ts` donne 1 passed (16,7 s).
  - Parcours : recherche ambiguë, choix, construction en direct, attribution, provenance dans l'inspecteur.
- Preuves `evidence/M6/` :
  - `address-ambiguous.png` (5 « rue de la Paix », aucun présélectionné) ;
  - `address-chosen.png` ;
  - `capitole-live.png` (v0 à v5, 9 tâches sur 9) ;
  - `capitole-inspector.png` ;
  - `live-capitole.json`.

**Correctifs**
- Le POST d'altimétrie expirait et un GET de 400 points renvoyait 414 : passage à des GET de 250 points.
- Attribution en double et mal formulée (« mise à jour du 2024 ») : une ligne par source, avec sa date la plus récente.

**Limites**
- **D032 partiel.** Façades, toits et matériaux ne sont pas observés. Les bâtiments réels sont des volumes extrudés à toit plat, sans enrichissement Blender (attributs BD TOPO de matériaux et de toiture non exploités).
- Seule la France métropolitaine est couverte (EPSG:2154). L'AOI est d'au plus 220 m de côté.
- RGE ALTI n'est plus produit depuis 2024 : le relief peut dater par rapport aux bâtiments.
- Pas de mobilier ni de végétation réels ; pas de PostGIS (calculs en mémoire avec `shapely`).
- Non déployé : rien n'est commité. En production, l'API devra joindre `data.geopf.fr` depuis le VPS.

### 2026-12-13 (suite) — Claude Code (Opus 5.5) — landing immersive et navigation — statut : livré
- Landing : le hero et cinq étapes en HTML défilent devant un village three.js procédural qui se construit (`frontend/src/domain/landing/`).
  - Repli sur une capture réelle sans WebGL ; mouvement réduit respecté ; three.js chargé à la demande.
  - Décisions et mesures : `design/decisions.md` ; captures : `evidence/landing/`.
- Navbar : lien « Studio » affiché seulement si `GET /api/wf/v1/me` répond 200 (suit `WF_MIN_ROLE`).
  - Vérifié en local avec un compte admin (Studio, Admin, Déconnexion, puis clic vers `/studio`) et par 2 tests.
  - En production : déployé, mais non testé connecté, faute d'identifiants admin.
- Prochain jalon : M6 (D030–D032 : géocodage, ingestion GIS, adresse réelle), voir `BACKLOG.md`.

### 2026-12-13 — Claude Code (Opus 5.5) — D026–D029 (M5) — statut : gate M5 vérifiée en local ; AT-13 partiel (1 % bas non atteint sur GPU intégré)
**Livré** (décisions : [ADR-terralyo-0005](ADR-terralyo-0005-m5-blender-agent-visual-qa.md), migration `0005_wf`)
- Runner Blender (`blender/runner.py`, `blender/registry.py`) :
  - Blender 4.5.17 LTS épinglé et vérifié ;
  - bundle de scripts approuvé (hash `90b98916…`) ;
  - paramètres validés par schéma ;
  - lancement headless sans autoexec, délai d'expiration avec arrêt du processus ;
  - sorties relues (liste blanche, 20 Mo, GLB analysé).
- Sept scripts (`blender/scripts/`) : `materials`, `sky`, `calibration`, `ground`, `building`, `furniture`, `vegetation`.
  - Publiés au catalogue avec source `.blend`, aperçu PNG et manifeste (licence, rapport, build, bounds).
  - Réutilisation par clé de cache (`catalogue.reuse`).
- Agent distant (`agent.py`, `remote.py`, `agent_requirements.txt`, hors image serveur) :
  - jetons `wfw_` dont seul le hash est stocké, liés au tenant, aux capacités et à une échéance de 90 jours, révocables ;
  - claim, heartbeat, artefacts (fence, hash et format vérifiés), complete et fail ;
  - délai de tâche appliqué par le serveur au heartbeat ;
  - blocage `no_worker` explicite quand aucun agent n'est connecté.
- Enrichissement (`enrich.py`, `POST …/enrich`) : 11 étapes Blender ou réemploi, puis assemblage, 3 × (capture, revue), gate jouable et performance.
  - Le placeur est volontairement naïf. Un ré-enrichissement garde la disposition corrigée par la QA.
- QA (`qa.py`, `GET /runs/{id}/qa`) :
  - règles : appui, houppier contre façade, porte dégagée, chevauchement, exposition, matériau absent, erreur de rendu, budget de triangles ;
  - corrections sur la seule entité concernée ;
  - la dernière itération garde la meilleure version et publie les constats restants.
- Performance : `qa.perf` exécute 3 passes de 60 s à 1080p, en temps réel, après préchargement des shaders et des textures.
  - Une passe où la fenêtre est masquée ou bridée est exclue et rend la mesure « partielle ».
- Runtime web :
  - bibliothèque de matériaux `wf/*` partagée, noms inconnus rapportés ;
  - `THREE.LOD` à partir de `wf_lod_max_m` ;
  - ciel HDR en fond et en éclairage par l'environnement, intensité du soleil mesurée, exposition ;
  - page `/wf-capture` pilotée par l'agent, sans session : le jeton est injecté par interception, hors du JavaScript de la page.
- Studio : panneau « Détail (Blender) » avec bouton d'enrichissement, workers et jetons (affichés une seule fois), QA (itérations, avant/après par vue, constats restants, performance).

**Commandes réellement exécutées et résultats**
- Pile locale réelle : API, worker CPU, PostgreSQL, et agent sur ce PC (Blender 4.5.17 et Edge du système via Playwright 1.66).
  - **Premier enrichissement :**
    - 11 tâches Blender réelles réussies en 7 min 50 s environ (matériaux 49 s, ciel 11 s, calibration 34 s, bâtiments 32 à 63 s) ;
    - assemblage réussi ;
    - QA 1 a échoué sur un bug de clé (`revision_id` écrasé par `complete_task`), corrigé (`captured_revision_id`).
  - **Deuxième enrichissement :** 11 étapes sur 11 réutilisées du catalogue, 3 captures réelles, revues, gate, puis performance.
  - **Monde neuf, même graine, build de production :** 11/11 réutilisées ; run réussi en 257 s.
    - QA 1 : 59 constats (score 266 : appui ×42, houppier ×11, porte ×5, chevauchement ×1) et 55 corrections locales.
    - QA 2 et QA 3 : score 0. Version gardée : QA 3.
- Calibration : `test_real_blender_calibration_is_one_metre` passe avec Blender réel (cube de 1,000 × 1,000 × 1,000 m).
- Performance mesurée sur ce PC : Intel UHD (ANGLE D3D11), 4 threads, Edge (Chromium 159), build de production, 1920 × 1080, DPR 1, 8,0 Mo chargés. 3 passes valides :

  | Passe | Moyenne | p95 | 1 % bas |
  |---|---|---|---|
  | 1 | 41,3 i/s | 30,2 ms | 19,6 i/s |
  | 2 | 33,4 i/s | 51,9 ms | 4,8 i/s |
  | 3 | 34,9 i/s | 46,1 ms | 6,8 i/s |

  Verdict « cible non atteinte sur ce matériel » : moyenne ≥ 30 atteinte, 1 % bas ≥ 24 non atteint.
  - Une mesure précédente sur le serveur de développement Vite, sans préchargement, donnait un 1 % bas de 4,7 à 7,2 i/s.
  - Deux passes d'une autre mesure, prises fenêtre masquée (1 i/s), ont révélé le bridage du navigateur, désormais détecté.
- `pytest tests/domain` :
  - PostgreSQL local avec `WF_BLENDER_PATH` : 90 passed (aucun skip, Blender réel compris) ;
  - SQLite : 87 passed, 3 skipped ;
  - `tests/domain/test_m5.py` (11) : bundle, jetons, protocole, enrichissement complet par agent simulé, réemploi, règles QA, placeur, performance bridée, Blender réel.
  - `test_requirements.py` vérifie aussi que l'agent et les scripts Blender restent hors de l'image serveur.
- `alembic` : `0005_wf` upgrade, downgrade (table et 3 colonnes supprimées) puis upgrade sur PostgreSQL vierge ; `alembic -n domain check` : aucun écart ; head `0005_wf`.
- Front : `npm run typecheck` OK, `npm run build` OK ; `npm run test` 179/182 (les mêmes 3 échecs châssis `App.test.tsx`), dont `m5Runtime.test.ts` (4).
- E2E Playwright (pile locale : API, worker, Vite, Edge) :
  - `live-build` 3/3, `m2-edits`, `m3-supervision`, `m4-play` (jouer, manette) passent.
  - `m4-play` « stable head » a d'abord échoué : le `POST /playable` a pris 3 min 10 s pour une limite de 120 s, avec des délais de connexion PostgreSQL pendant que le jeu tournait dans le navigateur.
  - Relancé seul sur la machine au repos, il passe (1 min 53 s) : la marge reste faible sur cette machine à 4 threads.
  - Le préchargement des shaders, essayé en mode jouer, cassait la marche et la manette (A/B) ; il est réservé à la page de capture.
- Preuves `evidence/M5/` :
  - `qa-{rue,aerienne,place,facade}-{before,after}.jpg` : captures réelles de QA 1 et QA 3 ;
  - `qa-report.json` : constats et corrections ;
  - `perf-1080p.json` ;
  - `calibration.png` et `calibration-report.json` ;
  - `material-library.png`.

**Correctifs**
- `blender_version` asynchrone dans l'agent.
- Clé `revision_id` écrasée dans les résultats de capture et de revue.
- Barre et pied de page du châssis visibles sur les captures : la page de capture passe au-dessus.
- Requêtes bloquées volontairement par l'agent comptées comme erreurs de rendu.
- Tâche distante qui dépassait son délai grâce aux heartbeats.
- Passes de performance bridées à 1 i/s (fenêtre masquée) : désormais détectées et exclues.
- Arbres retirés par la QA qui revenaient au ré-enrichissement.
- Préchargement en mode jouer retiré : il cassait les E2E M4 (A/B confirmé).

**Limites**
- **AT-13 partiel** : 1 % bas < 24 i/s sur un GPU intégré (Intel UHD), mesuré pendant que l'API, le worker, PostgreSQL et l'agent tournaient sur la même machine à 2 cœurs. Aucune mesure sur GPU dédié ni en production.
- QA géométrique et déterministe. Les captures sont des preuves ; elles ne sont pas critiquées par un modèle de vision (M7, D035). Le pavillon du café et la fontaine restent les primitives de M4.
- L'agent n'a pas été lancé contre la production : il faut l'accord de l'utilisateur et un jeton créé par lui. En production, seules les routes ont été vérifiées (401 attendu).
- Pas de compression des textures (KTX2) ni de Draco.

### 2026-12-13 — Claude Code (Opus 5.5) — D022–D025 (M4) — statut : gate M4 vérifiée en local, manette physique non testée
**Livré** (décisions : [ADR-terralyo-0004](ADR-terralyo-0004-m4-play-stable-head.md), migration `0004_wf`)
- Gameplay en données canoniques :
  - composant `collision` sur chaque entité maillée (`box` / `boxes` / `mesh` / `none`, `body: kinematic` pour la porte) ;
  - composant `interaction` (`door`, `pickup`, `toggle_audio`) et état initial ;
  - entité de spawn (`spawn`, `play.hidden`, `play.bounds_m`).
- Nouveaux actifs procéduraux versionnés : `pavilion-cafe`, `door-leaf`, `lantern`, `fountain`, `spawn-marker` (`generators/gameplay.py`) ; le plan de création ajoute `gameplay.setup` puis `play.validate`.
- Gate `play.validate` : spawn unique, dans les bornes, posé au sol, capsule libre ; collisions déclarées ; interactions valides. Succès → promotion CAS de `stable_head` (`TaskOutcome.promote`), refus si le work head a bougé.
  - une retouche d'un monde jouable repasse la gate ; un rollback garde l'ancien stable jusqu'à `POST …/playable` (idempotent, 409 `branch_busy`).
- Mode Jouer (`PlayView`, `playRuntime.ts`, `playPhysics.ts`) :
  - charge uniquement le snapshot stable, dans un second runtime ; le studio est suspendu pendant la partie ;
  - Rapier `@dimforge/rapier3d-compat` 0.21.0 (Apache-2.0, épinglé, import paresseux) : capsule cinématique 0,35 × 1,8 m, autostep, snap au sol, pente 50°, pas fixe 1/60, murs de bornes invisibles, respawn sous le sol ;
  - entrées : verrouillage du pointeur, clavier par `KeyboardEvent.code`, Gamepad API, zone morte radiale 0,15, remappage persistant, appui bref compté, Échap → pause ;
  - interactions : porte ouverte / fermée (ciblage du cadre si la porte est ouverte), lanterne ramassée, son de fontaine coupé / relancé ; retour HUD et son procédural ;
  - audio positionnel Three.js ;
  - badge « nouvelle version stable » : adoption seulement en pause, état migré, retour à l'ancienne version si la nouvelle est invalide.
- Sauvegardes serveur `wf_play_saves` (une par tenant / branche / utilisateur) : schéma strict, 16 Ko max, révision validée obligatoire (422 `not_stable`, 413, 422 `unsupported_schema`) ; migration côté client (`playSave.ts`).
- Studio : boutons « Jouer vN » et « Rendre jouable », libellé « stable jouable » dans la timeline.

**Commandes réellement exécutées et résultats**
- `pytest tests/domain` : PostgreSQL local 77 passed ; SQLite 75 passed, 2 skipped. `tests/domain/test_m4.py` (9) : actifs déterministes, création → stable, gate qui rejette les scènes invalides, retouche via gate, rollback, `/playable` idempotent, promotion CAS refusée, sauvegardes (aller-retour, validation, isolation), déterminisme.
- `alembic` : `0004_wf` upgrade, downgrade (`wf_play_saves` supprimée) puis upgrade sur PostgreSQL vierge ; `alembic -n domain check` : aucun écart.
- Front :
  - `npm run typecheck` OK, `npm run build` OK ;
  - `npm run test` : 175/178, mêmes 3 échecs châssis `App.test.tsx` ;
  - tests du domaine 18/18, dont `play.test.ts` (11 : zone morte, remappage, appui bref, migration d'état).
- `e2e/` Playwright sur base vierge : 8/8 en 6,5 min (M1 ×3, M2, M3, `m4-play.spec.ts` ×3) ; 0 erreur 5xx sur 2020 requêtes API, 0 traceback API ou worker.
  - partie : spawn, marche, mur bloquant, porte ouverte puis fermée, entrée dans le café, lanterne ramassée, son coupé / relancé, pause, sauvegarde, reprise ;
  - isolation : une retouche en cours n'affecte pas la partie ; badge puis adoption en pause ;
  - manette synthétique (Gamepad API simulée) avec remappage.
- Preuves `evidence/M4/` : `spawn.png`, `wall-collision.png`, `door-closed.png`, `door-open.png`, `inside-cafe.png`, `pickup.png`, `fountain.png`, `pause-saved.png`, `preview-ignored.png`, `new-stable-badge.png`, `adopted.png`, `gamepad-remap.png`. `evidence/M2/fork-of-v7.png` remplace `fork-of-v6.png` (le plan compte 2 étapes de plus).

**Correctifs**
- Boucle de rendu continue qui affamait les chargements sous GL logiciel : le rendu de jeu démarre après le chargement, aucun rendu en pause.
- Ralenti à bas fps : `MAX_STEPS` 15, dt plafonné à 0,25 s. Appuis plus courts qu'une image perdus : ensemble `tapped`.
- Échap ne libérait pas le verrou du pointeur, donc les clics du menu pause étaient interceptés.

**Limites**
- **Manette physique non testée** (aucune disponible) : seule la Gamepad API simulée est vérifiée. Caméra réelle vérifiée uniquement en navigateur headless.
- Pas de navmesh : navigation par contrôleur de personnage sur collisions.
- Gate conservatrice par AABB : un spawn près d'un volume non rectangulaire peut être refusé à tort.
- Migration `0004_wf` et worker en production vérifiés seulement par les routes (401 attendu), pas par une partie authentifiée.
- Environnement local : au premier lancement, Vite ré-optimise les dépendances en découvrant Rapier (recharger une fois) ; sous Windows, Postgres Docker coupe les connexions via `localhost` (IPv6), utiliser `127.0.0.1`.

### 2026-12-12 — Claude Code (Opus 5.5) — D017–D021 (M3) — statut : gate M3 vérifiée en local
**Livré** (décisions : [ADR-terralyo-0003](ADR-terralyo-0003-m3-supervision-ledger.md), migration `0003_wf`)
- Runs en DAG :
  - clés, dépendances, capacité et timeout par étape ; plan validé (aucun cycle) ;
  - réclamation seulement quand les dépendances ont réussi, branches parallèles ;
  - un échec marque ses dépendants `skipped`, et le run se termine.
- Superviseur en boucle propre, indépendante de l'exécution :
  - `run.heartbeat` toutes les 30 s, avec l'état de chaque tâche en vol (`active` / `silent` / `lost`) ;
  - `run.summary` par gabarit toutes les 120 s ; progression et `checkpoint.saved` réels ;
  - reprise des baux expirés.
- Exécuteurs concurrents (`WF_WORKER_CONCURRENCY`) :
  - annulation en vol (processus tué), timeout par tâche ;
  - arrêt propre : les tâches reviennent aussitôt à la file ;
  - registre des workers (`GET /workers`).
- Run `blocked` en attente de décision : `resume` réévalue la politique, `cancel` libère la branche.
- Ledger Decimal multi-scope (tenant, run) :
  - réservation sous verrou ordonné, puis appel hors transaction ;
  - `unknown` maintenu jusqu'au rapprochement (`POST /runs/{id}/costs/reconcile`, owner) ;
  - dépassement enregistré et bloquant, alertes 50 / 80 / 95 % ;
  - `GET /runs/{id}/costs` réel.
- Passerelle modèle :
  - LOCAL_ONLY : aucun fournisseur externe appelé ;
  - refus si tarif absent, tarif synthétique hors test, devise différente ou borne incalculable ;
  - réponse `settled` rejouée sans nouvel appel ;
  - fournisseurs : `local-rules/intent-fr@1` (coût API nul), et `mock-paid` synthétique réservé aux tests.
- Runs de diagnostic (`WF_DIAGNOSTICS`, désactivé par défaut) : SHA-256 itéré dans un processus `spawn`, reprenable depuis le checkpoint.
- Studio :
  - panneau de run : progression pondérée, dépendances, barre de progression, « silencieux depuis … — worker vivant », dernier signal du superviseur, résumé ;
  - bandeau « Run bloqué » avec Réessayer / Annuler ;
  - budget : mode, calculé, réservé, plafond, inconnu, détail des appels ;
  - coût externe dans la barre d'en-tête.
- Correctifs :
  - course à la création du tenant personnel : 500 à la première visite sur base vierge, présent depuis M0, vu en E2E ;
  - double séquence d'événement lors de la reprise de plusieurs baux sur une branche : vu au crash réel ;
  - SQLite : séquences d'événements sous écriture concurrente ;
  - cadence des battements et résumés tenue comme borne supérieure.

**Commandes réellement exécutées et résultats**
- `pytest tests/domain` (avant les correctifs du temps réel) : PostgreSQL local 67 passed ; SQLite 65 passed, 2 skipped (verrous de ligne PostgreSQL). `tests/domain/test_m3.py` compte aujourd'hui 25 tests :
  - DAG : validation, branches parallèles, échec → dépendants ignorés ;
  - timeout : processus interrompu en moins de 5 s ;
  - worker silencieux : battements `silent` avec le worker identifié, au moins 2 résumés, écart ≤ cadence + 1 s ;
  - annulation : processus tué en moins de 5 s ;
  - crash : checkpoint, bail expiré, reprise exacte (digest identique au calcul ininterrompu), un seul `task.completed` ;
  - deux baux expirés sur une même branche, repris en une seule passe ;
  - fencing des écritures de progression et de checkpoint ;
  - LOCAL_ONLY : fournisseur payant appelé 0 fois, run bloqué puis annulé, branche libérée ;
  - rejeu d'un appel `settled` après crash : 1 seul appel fournisseur ;
  - deux réservations concurrentes sous un plafond tenant pour une seule : une `settled`, une `refused` (PostgreSQL) ;
  - timeout fournisseur : réservation maintenue, pas de retry aveugle ; rapprochement idempotent (409 sur un autre montant) ; nouvelle tentative = nouvelle réservation (`retry_of`) ;
  - usage absent, catégorie non mappée ou erreur incertaine → `unknown` ;
  - rejet non facturé → réservation libérée ;
  - dépassement → enregistré en totalité, nouveaux appels bloqués ;
  - tarif absent ou synthétique refusé ;
  - fixture de coût exacte (0,0068) ; Decimal exact en base ;
  - isolation tenant des coûts ;
  - course sur le tenant personnel : test déterministe, en échec sans le correctif.
- `alembic` :
  - `0003_wf` : upgrade, downgrade puis upgrade sur PostgreSQL vierge ; `alembic -n domain check` : aucun écart ;
  - upgrade sur la base E2E existante (196 tâches M1/M2) : clés d'étape remplies depuis le handler, capacité `cpu`, timeout 300.
- Front :
  - `npm run typecheck` OK, `npm run build` OK ;
  - `npm run test` : 165/168, mêmes 3 échecs châssis `App.test.tsx` ;
  - `RunPanel.test.tsx` (3) dans les tests du domaine (8/8).
- `e2e/` Playwright sur base vierge : 5/5 (M1 ×3, M2, `m3-supervision.spec.ts`) ; 0 erreur 5xx sur 531 requêtes API. Preuves `evidence/M3/` : `silent-worker.png`, `dag-completed.png`, `cpu-progress.png`, `cancelled.png`, `local-only-blocked.png`.
- Vérification en temps réel, cadences par défaut (30 s, 120 s, silence 90 s), avec la pile locale réelle (`evidence/M3/realtime-*.json`) :
  - **Worker silencieux** (run de diagnostic de 300 s calibrées, 255 s réelles) :
    - battements à intervalle ≤ 28,7 s ;
    - résumés à 118,8 s puis 236,4 s ;
    - 5 battements marquent la tâche `silent` avec son worker identifié ;
    - 0 `task.progress` de la tâche silencieuse ; séquences contiguës ; run `succeeded`.
    - Une première passe montrait des écarts de 121 s et 38 s : un claim ou une complétion réarmait l'horloge des battements, et aucune marge n'était prévue pour la période de la boucle. Corrigé : l'horloge ne dépend plus que des battements eux-mêmes, avec un léger déclenchement anticipé.
  - **Crash** : worker, processus de calcul et API tués par `taskkill /F` pendant un DAG à deux tâches CPU parallèles (CPU A à 30 % avec checkpoint), puis relancés.
    - Bail expiré ; reprise par un nouveau processus worker depuis le checkpoint : CPU A à 40 920 000 sur 125 436 539 itérations, CPU B à 40 560 000 sur 41 812 179.
    - Un seul `task.completed` par tâche, 2 tentatives ; étape modèle exécutée une fois ; séquences contiguës.
    - Digest de CPU B recalculé sans interruption : identique (`fd39f54ede9997f8`).
    - Ce test a révélé un défaut : avec deux baux expirés sur une même branche, la reprise attribuait deux fois la même séquence d'événement. La transaction échouait à chaque passe, et le run restait bloqué. Cause : le châssis a `autoflush=False`, et la relecture de branche écrasait l'incrément non flushé. Corrigé (`lock_branch` flushe d'abord) et couvert par un test.
- Après ces deux correctifs : pytest PostgreSQL 68 passed, SQLite 66 passed, 2 skipped ; Playwright 5/5 à nouveau, 0 erreur 5xx sur 469 requêtes, 0 trace d'erreur côté worker.

**Coût** : développement inconnu ; runtime 0 USD (aucun appel externe ; les seules lignes du ledger sont locales ou refusées).

**Limites**
- Aucun adaptateur fournisseur réel ni tarif officiel : tout appel externe est refusé en production (pas de tarif, fournisseur synthétique non enregistré). Les adaptateurs réels viennent avec M7, sur autorisation explicite.
- Protocole worker distant HTTP (worker Blender sur le PC de l'utilisateur) reporté à M5. Le worker actuel accède directement à la base, comme le conteneur worker du châssis.
- Aucune commande pour lever un blocage de dépassement ; aucun rapprochement de facture exportée (seulement par ligne, à la main).
- Non vérifié en production avant ce push : migration `0003_wf`, worker M3 (le conteneur worker du châssis doit tourner).

**Prochaines actions** : M4 — runtime jouable (Rapier, entrées, interactions, stable head) (D022–D025).

### 2026-12-12 — Claude Code (Opus 5.5) — D012–D016 (M2) — statut : gate M2 vérifiée en local
**Livré** (décisions : [ADR-terralyo-0002](ADR-terralyo-0002-m2-catalogue-patches.md))
- Catalogue d'actifs par tenant, versions immuables (409 `version_immutable`), cache de générateur (réemploi avant création), lockfile par révision (`GET …/revisions/{id}/lock`), `GET /assets` (recherche, usage mondes/instances) et `GET /assets/{id}/versions/{v}`.
- Retouches locales `POST …/edits` (portée instance, LOCAL_ONLY) : interpréteur français par règles avec refus explicite ; matériau (surcharge d'instance), hauteur (étages, toiture suit), son (boucle WAV synthétisée, sans Blender), volume ; rapport d'impact typé/spatial avec hashes dérivés avant/après.
- `POST …/rollback` (nouveau commit, contenu identique prouvé par hash), `POST …/fork` (nouveau monde depuis une révision).
- Studio : panneau « Retoucher » avec suggestions, rapport « Dernière retouche » (reconstruit / inchangé / voisins) et « Annuler cette retouche », « Restaurer cette version » et « Dupliquer en nouveau monde » depuis l'historique, son spatial activable, timeline qui suit la tête ; page Studio : « Bibliothèque » (réemploi).
- Correctif SSE : lectures DB protégées de l'annulation (une coupure client cassait une connexion du pool → 500 sur une autre requête ; observé en E2E).

**Commandes réellement exécutées et résultats**
- `pytest tests/domain` : SQLite 42 passed, 1 skipped ; Postgres local (`WF_TEST_DATABASE_URL`) 43 passed. Dont `tests/domain/test_m2.py` (19) : réemploi 2 mondes (aucun octet reconstruit, 5 blobs pour 2 mondes), immutabilité, non-propagation de v1.1.0, retouche matériau (seuls `materials` changent ; mesh/collision/nav/audio identiques ; autre monde identique), audio (WAV servi, réemployé, aucun Blender), géométrie (collision change, nav non), validations 422/404, 409 stale/busy, idempotence, commit concurrent → échec sans écrasement, rollback (content_hash = cible, historique conservé), fork, isolation tenant.
- `alembic` : upgrade/downgrade/upgrade `0002_wf` sur Postgres, `alembic -n domain check` : aucun écart.
- Front : `npm run typecheck` OK, `npm run build` OK, `npm run test` 162/165 (mêmes 3 échecs châssis `App.test.tsx`).
- `e2e/` Playwright : 4/4, deux passes consécutives (M1 ×3 + `m2-edits.spec.ts`). Preuves `evidence/M2/` : `before-edits.png`, `edit-material.png`, `edit-geometry.png`, `edit-audio.png`, `edit-refused.png`, `restored-v2.png`, `fork-of-v6.png`, `library.png`.

**Coût** : développement inconnu ; runtime 0 USD (aucun appel IA).

**Limites**
- Interprétation des retouches par règles (vocabulaire fermé), pas d'IA avant M7.
- Collision/navigation = descripteurs dérivés (boîtes, emprises) jusqu'à M4 ; aucune rotation gérée par l'analyse d'impact.
- Son : vérifié chargé et attaché (marqueur, source positionnelle) ; écoute réelle non vérifiable en headless.
- Non vérifié en production avant ce push : migration `0002_wf` et worker.

**Prochaines actions** : M3 — superviseur/DAG, worker CPU, ledger de coûts et passerelle modèle (mocks/local) (D017–D021).

### 2026-12-12 — Claude Code (Opus 5.5) — D001–D011 (M0 + M1) — statut : M1 `preview` vérifié en local
**Livré**
- Backend `app/domain/worldfactory/` : tables `wf_*` (migration `alembic/domain/versions/0001_wf…`), tenants personnels + ACL, journal d'événements durable par branche (séquences contiguës, CAS sur `work_head`, `stable_head` séparé), révisions avec manifeste matérialisé et hash canonique, CAS blobs SHA-256 (db/fs) avec références par tenant, file de tâches Postgres (claim `SKIP LOCKED`, bail + fence, reprise, pause/reprise/annulation, superviseur, heartbeat), idempotence, enveloppe d'erreur, SSE avec `Last-Event-ID` et contrôle `resync_required`.
- Générateur déterministe greybox (seed) : terrain 100×100 m, rue 8 m + trottoirs, 5 bâtiments GLB instanciés, toitures enfants, variante d'enduit ; 4 révisions réelles.
- Frontend `frontend/src/domain/worldfactory/` : réducteur TS identique au Python (fixture croisée), client SSE avec reprise, store, pool d'actifs refcount, runtime three.js (calibration 1 m, swap atomique, rendu à la demande), studio (arbre, viewport, tâches, inspecteur, événements, timeline, historique / retour au direct).
- Landing réelle + description SEO (`<SEO>`), image hero = capture réelle du studio.

**Commandes réellement exécutées et résultats**
- `pytest tests/domain` (SQLite) : 22 passed, 1 skipped (le test de claims concurrents exige Postgres).
- `WF_TEST_DATABASE_URL=postgresql+asyncpg://…localhost… pytest tests/domain` (postgres:16.3-alpine local) : 23 passed.
- `alembic` chaîne complète sur Postgres vierge, downgrade/upgrade du domaine, `alembic -n domain check` : aucun écart modèle/migration.
- `npm run typecheck` : OK. `npm run build` : OK. `npm run test` : 162/165 — les 3 échecs `src/App.test.tsx` (« Bienvenue ») existent à l'identique sur le châssis non modifié.
- `e2e/` Playwright (Chromium, WebGL2 SwiftShader, pile locale réelle API + worker + Vite + Postgres) : 3/3 — construction en direct + rejeu d'historique, coupure réseau pendant le run puis reprise sans trou ni resync, landing 1440/390 px sans débordement. La garde `useInRouterContext` de la landing a été ajoutée après la dernière passe E2E (couverte par les tests unitaires).
- Preuves : `evidence/M1/` (`live-final.png`, `revision-1..3.png`, `revision-4-live.png`, `after-reconnect.png`, `landing-1440.png`, `landing-390.png`, `landing-scrolled-1440.png`).
- Mesure : un run complet sans navigateur se termine en < 1 s ; 12 entités, 18 draw calls, 160 triangles.

**Coût de développement** : inconnu (non observable depuis le CLI). Coût runtime : 0 USD (aucun appel).

**Limites et blocages**
- Non vérifié en production : la migration et le worker tourneront au premier déploiement ; `PROJECT_NAME` vient du `.env` serveur.
- Pas de GPU matériel testé (SwiftShader uniquement) ; pas de profil de performance sur machine cible.
- `/data` sans volume : blobs en base (`WF_BLOB_STORAGE=db`) jusqu'à activation de `project.data_volume`.
- Sous Git Bash (Windows), `vitest` échoue au chargement (« failed to find the current suite ») ; lancer les tests depuis PowerShell.

**Incident de déploiement (corrigé)** : premier push (`b70e06b`) déployé sans routes `/api/wf/v1` — `jsonschema`/`referencing` absents de `requirements.domain.txt` (présents seulement dans le venv local) et le core ignore silencieusement un `ImportError` du routeur métier. Correctif : dépendances épinglées + `tests/domain/test_requirements.py`, qui échoue si un import tiers de `app/domain` n'est pas installé par l'image.

**Prochaines actions** : M2 — catalogue d'actifs, patchs ciblés par entité, cache et reconstruction sélective, fork/rollback (D012–D016).
