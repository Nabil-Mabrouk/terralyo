# Décisions de design du projet

Consigner ici les décisions qui ne sont pas déductibles des fichiers : audience,
preuves disponibles, raisons des changements, compromis et résultats de revue.
Les règles du style sont dans `design/styles/`. Ne pas recopier leur contenu ici.

## 2026-12-12 — Landing terralyo (M1)
- Audience : premiers utilisateurs et créateurs curieux ; le produit n'est pas ouvert, d'où le badge « En développement » et la capture d'email comme seul appel à l'action.
- Style conservé : `legacy` / skin `clean` du brief (« landing classique, sans effets 3D »). La 3D est montrée par une vraie capture du studio (`frontend/public/media/live-build.png`, issue du test E2E M1), pas par une illustration.
- Ton : aucune promesse non tenue. Les retouches locales sont annoncées « Prévu », la FAQ dit que l'essai n'est pas ouvert et que la fidélité à une adresse n'est pas encore là.
- SEO : description dans `<SEO>` (`LANDING_DESCRIPTION` de `frontend/src/pages/Landing.tsx`) ; `project.description` des réponses Copier reste à l'opérateur.
- Revue : captures 1440 et 390 px dans `docs/world-factory/development/evidence/M1/`, pas de débordement horizontal (vérifié par le test).

## 2026-12-13 — Landing immersive (récit 3D)
- Demande de l'utilisateur : la landing manquait d'immersion pour un projet de cette ampleur. Le choix « sans effets 3D » de M1 est abandonné.
- Composition :
  - le hero et cinq étapes (sol, volumes, matières, lumière, jouable) restent du texte HTML ;
  - ils défilent devant une illustration three.js fixe (`frontend/src/domain/landing/`) : un village méditerranéen procédural qui se construit avec le défilement ;
  - la caméra vole du plan aérien jusqu'à la rue, à hauteur d'yeux, au crépuscule.
- Le reste de la landing (principes, FAQ, email) prolonge la palette de nuit ; la Navbar devient sombre et translucide sur cette page.
- Honnêteté :
  - la scène est signalée « Illustration calculée en direct dans votre navigateur » ;
  - les étapes ne décrivent que ce qui existe (révisions, générateurs Blender, QA sur captures, mode jouer) ;
  - la vraie construction se suit dans le studio.
- Accessibilité et performance :
  - canvas `aria-hidden` ;
  - `prefers-reduced-motion` : un plan fixe par étape, sans vol ni respiration ;
  - sans WebGL ou avec « économie de données » : repli sur la capture réelle du studio ;
  - three.js chargé à la demande (chunk séparé), donc premier affichage inchangé ;
  - pause hors écran ou onglet caché ;
  - ombres puis résolution réduites si les images sont lentes ;
  - mobile : sans ombres, champ élargi, cartes en bas d'écran.
- Mesuré sur le PC de développement (Intel UHD, Edge, 1440 × 900) : 38 à 50 i/s selon l'étape, sans débordement horizontal à 390 et 1440 px.
- Captures (JPEG) : `docs/world-factory/development/evidence/landing/`.
