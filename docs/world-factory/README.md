# World Factory — AI Game Studio Skills V2.0

Kit de lancement du développement pour Codex et Claude Code. 63 skills V1 conservés, 22 nouveaux (85). Objectif : adresse/prompt → monde 3D web photoréaliste et jouable, création progressive observable, réutilisation d'assets, modifications locales, maîtrise du coût IA. Contabo existant, rendu dans navigateur. Aucun service payant supplémentaire sauf modèles IA autorisés. Ce kit ne contient pas la plateforme terminée, les modèles IA, assets photoréalistes ou une installation Contabo opérationnelle.

## Démarrage en 4 étapes
1. Extraire cette archive dans le dossier du projet ; si projet existant, inspecter diff et intégrer sans écraser ses fichiers. Git recommandé (ne pas commit secrets et blobs lourds). Ouvrir terminal à la racine.
2. Exécuter `python tools/validate_kit.py` et `python -m unittest discover -s tests -v`. JSON Schema : installer `jsonschema` dans environnement virtuel si absent (optionnel pour validator V1, requis pour validation complète). Pas d'appel API payant.
3. Codex : lancer depuis la racine avec `AGENTS.md` ; Claude Code : `CLAUDE.md` importe AGENTS.md. Pour découverte native Claude, `python tools/sync_claude_skills.py` ; sinon lire l'index. Vérifier version et capacité de découverte de l'outil. Ne pas charger tous les skills dans contexte.
4. Copier le prompt `prompts/START.md`. L'agent commence M0 puis M1 (fixture 3D réelle, live deltas et timeline), écrit code apps, preuves et `development/STATUS.md`. Pour reprendre : `prompts/RESUME.md`.

## Premiers éléments exécutables

`python tools/preflight.py` effectue un inventaire local en lecture seule. `python tools/make_live_fixture.py .local/greybox` crée de vrais fichiers GLB (terrain, route, cinq bâtiments instanciés), un snapshot et trois deltas. Cette fixture n’est ni photoréaliste ni jouable ; elle permet à l’agent d’intégrer le vrai moteur de visualisation sans appel IA. Voir [recette M1](docs/implementation/M1-live-fixture.md).

## Lecture de référence (ordre)
- [Vision](docs/00-vision.md), [spécification produit](docs/01-product-spec.md), [architecture](docs/02-architecture.md), [direction artistique et UX](docs/03-visual-experience.md).
- [Reconstruction géographique](docs/04-geospatial.md), [orchestration et skills runtime](docs/05-production-runtime.md), [données/API/SSE](docs/06-data-and-api.md).
- [Contabo](docs/07-deployment-contabo.md), [sécurité et coûts](docs/08-security-and-cost.md), [roadmap et critères de réception](docs/09-roadmap-acceptance.md), [guide agents](docs/10-agent-workflow.md), [sources](docs/SOURCES.md).
- [Backlog](development/BACKLOG.md), [état initial](development/STATUS.md), [index des skills](SKILLS.md). ADR dans `docs/adr/`.

## Contenu
`.agents/skills/` source canonique ; `contracts/` V1 adaptés, `contracts/web/` schémas wire et OpenAPI de départ, `examples/` et `examples/web/` fixtures synthétiques ; `tools/studio_core.py` primitives SQLite/CAS/budget ; `tools/web_protocol.py` réducteur Python de référence ; `tests/` tests unitaires. Les templates `deploy/` ne constituent pas une stack fonctionnelle. Les documents historiques V1 dans `docs/` sont non normatifs pour la nouvelle architecture. `VERIFICATION.md` précise validations réellement exécutées et limites.

## Politique de production
Le modèle IA est interchangeable, local par défaut. Seuls appels payants IA explicitement autorisés ; prix réels versionnés, réservation atomique, ledger et rapprochement, inconnus explicitement affichés. Codex/Claude Code sont outils de développement, pas runtime obligatoire. Pas de source de données ni d'asset sous licence incompatible. Pas de déploiement public avant tests sécurité et accord. Ne jamais présenter la fixture synthétique comme résultat réel. L'agent doit développer le moteur complet, les intégrations Blender/Three.js, la passerelle IA et l'UI selon la roadmap. Le ZIP n'est ni une application installable ni un jeu final.
