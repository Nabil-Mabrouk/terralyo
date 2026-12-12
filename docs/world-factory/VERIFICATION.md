# Vérification du kit V2.0 — 12 décembre 2026

Exécutée dans l'environnement de création de l'archive, sans API facturable ni accès au serveur Contabo.

- Archive V1 : les 91 chemins de fichiers d'origine sont présents dans V2. Les documents normatifs racine, index, config, contrats et certains skills ont été adaptés ; les README et AGENTS V1 sont également archivés sous docs/ (historiques). 63 compétences d'origine conservées ; 22 nouvelles, total 85.
- `python tools/validate_kit.py` : 85 skills, métadonnées, sections et liens vérifiés ; 0 erreur. 3 fixtures V1 et 6 fixtures V2 + stream contrôlés avec jsonschema.
- `python -m unittest discover -s tests -v` : 16 tests réussis (6 hérités, 9 reducer, 1 génération/structure GLB et réemploi). Les tests de reducer couvrent duplicate, gap, stale base, stream, stable head, parent, immutabilité et patch local. Les tests GLB contrôlent header, accessors, hashes et scène, pas le rendu GPU.
- `python tools/make_live_fixture.py <tempdir>` : génération effective de quatre GLB primitifs et trois commits ; snapshot et événements conformes aux schemas V2. Aucun jeu jouable généré.
- `python tools/sync_claude_skills.py` : testé deux fois sur copie temporaire, 85 fichiers synchronisés, liens relatifs valides ; aucune copie dupliquée dans l'archive. La découverte effective par la CLI dépend de sa version et n'a pas été testée ici.
- `contracts/web/openapi.yaml` : parsing YAML valide ; contrat de départ, pas validation OpenAPI complète ni serveur implémenté.

## Non réalisé / limites
Pas d'application React/FastAPI, serveur API/SSE, DB PostgreSQL réelle, runtime Rapier, Blender, test navigateur, rendu photoréaliste, manette physique, appel modèle externe, géocodage réseau, déploiement ou test sur Contabo. Le code inclus est un socle local de référence, non une implémentation sécurisée de production. Les objectifs de performance et cadences sont cibles configurables, pas mesures obtenues. Profil VPS, domaine et modèles réels restent à confirmer. Les contrats et backlog décrivent les développements à effectuer par Codex/Claude Code ; ne pas interpréter les fixtures synthétiques ou les maquettes comme un produit terminé.
