# Contrat de production et conventions

**Complément V2 :** pour le web, appliquer `../docs/02-architecture.md` et `../docs/06-data-and-api.md` : Three.js/Rapier, PostgreSQL/PostGIS, work/stable heads, journal durable par branche. Les conventions V1 Godot/SQLite restent utilisables pour export natif et primitives de référence.

## Dossiers du futur studio
`libraries/` catalogue et manifests ; `blobs/sha256/` contenu immuable ; `generators/` sources versionnées ; `games/<game_id>/` monde canonique, entités, lockfile, patches, save schema ; `runs/<run_id>/` journal, plan, checkpoints, métriques, logs et rapports ; `builds/<game_id>/<revision>/` artefacts immuables. Ce kit ne crée pas ces services ; les agents doivent implémenter les adaptateurs nécessaires. `.agents/skills` est la racine canonique de ce kit ; configurer la découverte selon le client utilisé, ou copier/synchroniser vers sa racine native sans dupliquer les sources.

## Identité et unités
IDs logiques stables (UUID ou slug immuable namespacé), distincts des NodePaths Godot et des chemins Blender ; les entités enfants gardent leurs IDs quand la géométrie change. Mètres, secondes, kilogrammes, degrés pour les manifests (conversion en radians seulement à l'adaptateur), repère monde Y-up, +X droite, -Z avant convention projet ; GLB export via conversion unique Blender Z-up → glTF/Godot Y-up. Échelle 1 m = 1 unité. Matrices documentées, pivots, origine et axes vérifiés avec un cube 1 m et un marqueur avant. UTC ISO 8601 pour logs, devise explicite et Decimal pour argent.

## Contrats de données
- `asset`: identité, version immuable, catégorie, source, droits, métriques, entrées paramétrables, interfaces (sockets, comportements), fichiers avec SHA-256, dépendances exactes. Distinction `candidate` / `validated` / `deprecated`; pas de publication si droit inconnu.
- `entity`: ID, parent, référence asset@version, transform, overrides autorisés, état initial, composants, interfaces ; état runtime distinct. Les enfants référencés ne sont pas aplatis dans une géométrie sans identité.
- `world`: seed, version de schéma, style, limites, budget performance, entités/chunks, entrées, lockfile. Les instances peuvent coexister avec des versions différentes d'un même actif ; lockfile keyed par asset@version, pas seulement par nom.
- `task`: ID, run, skill, entrées et hashes, outputs attendus, dépendances, propriétaire, limites de temps/itérations/budget, statut, preuves. Statuts `queued`, `running`, `validating`, `succeeded`, `failed`, `blocked`, `skipped`, `cancelled`; checkpoint durable à chaque transition.
- `patch`: révision de base, scope, opérations typées, préconditions, liste d'impact, résultats des tests, inverse ou snapshot. Échec de précondition = conflit, jamais overwrite.
- `event`: séquence monotone par run, UTC, niveau, phase, tâche, statut, texte humain, compteurs vérifiés, coût, blocage et chemins de preuve.

## API cible (à implémenter ; signatures conceptuelles)
`catalog.search(query, filters)`, `catalog.get(asset_ref)`, `catalog.stage(manifest)`, `catalog.publish(candidate, evidence)` ; `world.resolve(selection)`, `world.read(entity_id, revision)`, `world.plan_patch(ops, scope)`, `world.stage(patch)` ; `deps.impact(changes)`, `build.execute(task_graph)`, `qa.run(test_set)`, `revision.commit(expected_base)`, `revision.rollback(revision)` ; `models.reserve(max_cost)`, `models.invoke(reservation, request)`, `models.settle(usage)`, `events.emit(event)`. Les outils inclus sont des primitives locales, pas ces API complètes.

## Graphe / cache / build
Arête source → consommateur annotée par champs (`geometry`, `bounds`, `socket`, `material`, `audio`, `behaviour`, `nav`, `lighting`, `all`) ; invalidation transitive et spatiale (chunks voisins, marge de navigation, lumière/ombres, LOD). Un DAG de tâches est distinct du graphe d'entités qui peut comporter des références cycliques légitimes. Pour cache : empreinte canonique des entrées, hashes, versions outil/plugin/générateur, paramètres, seed, environnement déterminant ; vérifier outputs/hashes avant hit. Résultat non déterministe IA sauvegardé comme source ; rejouer n'implique pas de rappeler le modèle. Une révision change seulement les artefacts invalidés ; export final peut reconditionner tout le package sans recréer les actifs. Bakes globaux peuvent élargir le coût ; mesurer et documenter.

## Validation
Chaque tâche a des tests déterministes et, selon besoin, inspection visuelle/audio. Un score IA n'est pas une preuve seule. Retenir preuve brute (captures, métriques, logs et commandes), version du test, machine et mode rendu. Vérifier non-régression des zones non touchées (hashes et tests). Distinguer validé automatique, inspection humaine nécessaire, non testé. Les règles chiffrées du kit sont des défauts de conception configurables, pas des benchmarks mesurés.

## Sources et versions
Vérifier la documentation de la version réellement installée avant d'utiliser une API : `https://agentskills.io/specification`, `https://docs.godotengine.org/en/stable/`, `https://docs.blender.org/manual/en/latest/advanced/command_line/`, `https://polyhaven.com/license`, `https://ambientcg.com/index.php`, `https://www.openstreetmap.org/copyright`. Tarifs : `https://platform.openai.com/pricing/`, `https://developers.openai.com/api/docs/guides/prompt-caching`, `https://platform.claude.com/docs/en/about-claude/pricing`. Les sources externes peuvent évoluer ; ne jamais déduire le tarif du nom marketing d'un modèle.
