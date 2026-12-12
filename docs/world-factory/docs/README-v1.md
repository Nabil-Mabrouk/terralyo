# AI Game Studio — kit de compétences v1.0

Kit de développement d'un studio de jeux piloté par agents, en français avec identifiants techniques anglais. Il contient **63 skills opérationnels**, des contrats communs, des exemples et des primitives Python testées. Ce n'est pas encore un moteur de génération autonome ni un jeu : les agents doivent implémenter les services décrits et les connecter à Blender/Godot, au client agent et aux modèles choisis. Aucun service externe payant n'est nécessaire pour lire et tester ce kit.

## Installation

1. Décompresser l'archive dans un dossier de travail. Copier `AGENTS.md`, `.agents/skills/`, `contracts/`, `examples/`, `config/`, `tools/`, `tests/`, `SKILLS.md` et `skill-index.json` à la racine du futur dépôt (fusionner AGENTS.md après revue s'il existe déjà). Attention aux dossiers cachés `.agents`.
2. Configurer la découverte de skills du client agent utilisé (Codex, Claude Code, OpenCode, autre) ; les chemins natifs diffèrent. Si le client impose `.claude/skills` ou une autre racine, conserver le kit canonique et configurer un lien ou adapter les liens relatifs lors de la synchronisation. Ne pas copier un SKILL.md seul sans ses contrats. Vérifier la détection et la lecture du premier skill avant une mission longue.
3. Copier `config/studio.example.json` vers la config locale ; par défaut `LOCAL_ONLY`, budget externe zéro. Renseigner matériel et versions réellement installées. Ne pas fournir une clé API tant que la passerelle n'est pas testée. Les modèles externes ne deviennent payants qu'avec un plafond autorisé, un tarif réel et un canal mesurable. Les abonnements chat ne garantissent pas accès API.
4. Installer/configurer uniquement les outils gratuits nécessaires : Python 3, Godot 4 stable, Blender stable/LTS, Git, SQLite (Python standard), moteur LLM local selon machine. Aucun plugin tiers imposé. Vérifier chaque version et licence.
5. Tester les primitives locales : `python -m unittest discover -s tests -v`. Vérifier le kit : `python tools/validate_kit.py` (validation JSON Schema supplémentaire si `jsonschema` est installé).

## Premier prompt recommandé (développer l'infrastructure)

> Initialise le studio selon AGENTS.md et les skills. Implémente le socle minimal, en priorité catalogue immuable, registre d'entités, patches incrémentaux, budget IA et reporting. Exécute les tests d'architecture A–I de contracts/quality.md. Ne commence pas une production massive avant validation du socle. Modèles locaux par défaut. Donne des retours réguliers.

## Prompt après mise en place

> CREATE: Un village méditerranéen photoréaliste, jouable à la manette.

> IMPROVE: Rends la façade du bâtiment sélectionné plus réaliste.

> MODIFY: Baisse le volume de la fontaine.

> CREATE: Un second village, réutilise tous les actifs compatibles.

## Ordre recommandé d'implémentation

| Étape | Composants à construire | Preuve obligatoire |
|---|---|---|
| 0 | Adaptateurs, détection outils, sécurité, journal, préflight | CLI Blender/Godot et tests de capacité, événements persistants |
| 1 | Catalogue local, CAS, manifest, droits, lockfiles, recherche | 2 fichiers identiques → 1 blob ; v2 ne modifie pas v1 |
| 2 | Registre stable, patch, impact typé/spatial, cache, revisions | Patch matériau et audio ne régénère pas meshes/nav ; rollback |
| 3 | Passerelle IA, prix normalisés, réservations, rapprochement, supervision | Concurrence et erreurs usage ; heartbeat réel pendant worker silencieux |
| 4 | Chassis Godot, joueur, collisions, interactions, save et greybox | 5 bâtiments, 2 portes, parcours joystick, build lancé |
| 5 | Générateurs Blender, matériaux, assets, assemblage | Un bâtiment et une place crédibles, sources et dépendances |
| 6 | Critique visuelle, correction, perf, QA et export | Captures réelles, métriques sur GPU, test manette physique si possible |
| 7 | Deuxième jeu et tests multi-projets | Réemploi mesuré, versionnement, indépendance des builds |

Chaque étape est une livraison contrôlable. Si une étape prend du temps, le superviseur produit des événements et preuves, sans LLM payant pour le reporting.

## Contenu

- `AGENTS.md` : politique permanente, à charger au début de toute mission.
- `SKILLS.md` et `skill-index.json` : index humain et machine des 63 compétences. Toutes les descriptions sont spécifiques à leur domaine.
- `.agents/skills/<nom>/SKILL.md` : activation, entrées, sorties, procédure, tests, échecs, exemple, traces et références.
- `contracts/` : production, coûts, reporting, qualité, workflows et JSON Schema structurels. Les schémas ne remplacent pas validation sémantique ou preuve de droits.
- `examples/` : fixtures illustratives (aucun actif réel, tarif synthétique interdit en production).
- `tools/studio_core.py` : exemples exécutables CAS, hash canonique, propagation d'impact typé, registre SQLite, coût Decimal, réservations et progression. Ce code n'est pas une passerelle API réelle ni un système de build. L'impact spatial, la politique d'autorisation, la gestion d'overrun par superviseur, le mapping des usages par provider et le rapprochement doivent être implémentés. Le stockage CAS de référence utilise hard links locaux : adapter si filesystem non compatible.
- `tests/` : tests unitaires des primitives. Pas de test Blender/Godot dans cet environnement.

## Choix et limites

Godot/Blender sont la toolchain de référence, remplaçable via adaptateurs. Les objectifs 1080p30, 30 s heartbeat, 120 s résumé, 2 retries et 3 itérations visuelles sont des défauts de conception configurables, non des performances constatées. Le kit ne contient ni modèles LLM, ni textures, ni jeu, ni génération 3D préfabriquée, ni intégration API fournisseur ; il contient les procédures pour les construire et les vérifier. Un runtime indépendant doit mettre en oeuvre le reporting et la comptabilité ; une simple instruction dans SKILL.md ne crée pas de processus de fond. Les versions et licences des logiciels, des poids LLM, des assets et les prix doivent être vérifiés au moment de l'utilisation.
