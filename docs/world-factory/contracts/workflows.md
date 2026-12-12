# Recettes de missions — orchestration minimale

**V2 :** `progressive-world-generation`, `scene-delta-protocol`, `web-scene-runtime`, `web-gameplay` et `event-streaming` complètent CREATE et MODIFY. Produire des previews réelles dès greybox et promouvoir stable après gates ; ordre détaillé dans docs/05-production-runtime.md et roadmap. Godot n’est obligatoire que pour export natif explicitement demandé.

## CREATE (nouveau jeu)
1. orchestration + project-bootstrap + model-routing + ai-cost-accounting + progress-reporting : run, outil, budget, plan et preuve de préflight.
2. world-design + game-design + art-direction + urban-planning (+ geospatial-import si nécessaire) : world canonique, brief, plan et exigences. G0.
3. terrain-generation + greybox + entity-registry + player-controller + physics + navigation : scène jouable primitive. G1.
4. asset-search → asset-customization / procedural-modelling / asset-acquisition / asset-generation, puis asset-quality-control + asset-cataloguing + asset-versioning. Paralléliser par besoin disjoint. G2.
5. architecture + materials-pbr + vegetation + street-furniture + interior-design + environmental-storytelling + scene-assembly + lighting (+ weather/chunk-streaming) : scène détaillée, preview et critique visuelle. G3.
6. object-interaction + npc-behaviour (+ character/animation/dialogue/vehicle selon scope) + environmental-audio + save-game : interactions testées. G4.
7. automated-playtesting + visual-quality-assessment + performance-optimization + regression-testing + quality-gates : réparation incrémentale, preuves et profil. G5.
8. licence-compliance + build-and-export + quality-gates : export indépendant, smoke et rapport. G6. skill-improvement + production-cost-optimization : postmortem.

## MODIFY / IMPROVE (sélection d'un objet)
1. entity-selection → récupérer ID, base et composant. L'agent détermine opération et périmètre instance ; en cas ambiguïté demander sélection ciblée.
2. dependency-analysis → impact old/new, cache, coût et tests. Expliquer si bakes/chunks voisins sont invalidés. Refuser modification globale silencieuse.
3. scene-patching → staging, préconditions, snapshot. Selon composant, materials-pbr / architecture / environmental-audio / object-interaction / asset-customization. Aucun autre asset à recréer.
4. incremental-build → exécuter DAG invalidé ; visual-quality-assessment / automated-playtesting / regression-testing. Comparer captures et hashes hors scope.
5. Commit CAS ; state-migration si nécessaire ; rollback-recovery si fail. Conserver ancienne version ; publier une variante générique validée uniquement dans scope autorisé.
6. Rapporter patch, temps réel, coûts IA, artefacts invalidés/préservés, preview, tests et undo. Vérifier état utilisateur conservé.

## EXTEND (ajouter district)
Figer existant et sockets frontières ; étendre plan et chunks, recherche catalogue puis greybox local ; invalider connexions terrain/routes/nav/lumière adjacentes ; préserver IDs/saves et smoke ancien parcours. Pas de réinterprétation du monde existant.

## MIGRATE (asset version supérieure)
asset-migration : inventaire consommateurs, dry-run par jeu, autorisation scope explicite, patches séparés, revalidation et rollback ; aucun effet sur jeux non sélectionnés.

## BUILD (export)
Ne pas régénérer assets si révision validée : vérifier cache, lockfile, licences et gates, exporter et smoke réel. Emballer le build entier peut être nécessaire mais ne signifie pas reconstruire sa géométrie.

## Exemples de reporting par mission
- Début : objectif, scope, modèle, budget, risques et critères. Les agents proposent un plan puis exécutent ; pas de confirmation pour chaque détail créatif.
- Jalon : « Greybox validée : 5 bâtiments, 2 portes, parcours spawn→place→café. 8/15 tests pass ; 7 non exécutés. Coût externe 0. » Exemple fictif.
- Blocage : « Vision GPU indisponible : la scène n'est pas validée visuellement ; vérifications structurelles pass. Repli sur mode local/partial. »
- Patch : « Façade B007 matériau modifié. 2 tâches rebuild, 3 tests ; hashes collision/nav inchangés ; durée et coût mesurés. »
- Fin : version, chemin build, preuves, réutilisation, coût réel/calculé/réservé, inconnus, défauts et prochaines améliorations.
