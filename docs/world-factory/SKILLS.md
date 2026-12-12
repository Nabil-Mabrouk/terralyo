# Catalogue des compétences V2 — 85 skills

Charger uniquement les compétences nécessaires. Les compétences V1 sont conservées ; les docs V2 priment pour le web.

## Gouvernance, exécution et coûts

- [orchestration](.agents/skills/orchestration/SKILL.md) : Décomposer CREATE, MODIFY, IMPROVE, EXTEND ou BUILD en tâches autonomes, ordonnancer et superviser le travail.
- [model-routing](.agents/skills/model-routing/SKILL.md) : Choisir un modèle local ou externe autorisé en fonction de la tâche, des capacités et du budget, sans fallback payant implicite.
- [ai-cost-accounting](.agents/skills/ai-cost-accounting/SKILL.md) : Contrôler et suivre précisément réservations, usages, estimations, coûts facturés et budgets multi-niveaux.
- [progress-reporting](.agents/skills/progress-reporting/SKILL.md) : Donner des retours réguliers et vérifiables pendant les productions longues, suivre coûts, jalons, previews et blocages.
- [project-bootstrap](.agents/skills/project-bootstrap/SKILL.md) : Créer un projet indépendant depuis un chassis versionné et vérifier outils, matériel, chemins, licences et isolation.
- [skill-improvement](.agents/skills/skill-improvement/SKILL.md) : Capitaliser incidents, méthodes, tests et générateurs, proposer modifications skills versionnées sans auto-dérive.
- [production-cost-optimization](.agents/skills/production-cost-optimization/SKILL.md) : Mesurer coût réel de production et modifications, maximiser capitalisation, arbitrer qualité/temps/IA.
- [security-sandbox](.agents/skills/security-sandbox/SKILL.md) : Isoler agents et outils, protéger secrets, imports, écritures et appels réseau/IA.
- [toolchain-integration](.agents/skills/toolchain-integration/SKILL.md) : Implémenter interfaces stables entre agents, Blender, Godot, Python, stockage et éventuel MCP, sans dépendance payante.

## Conception du jeu et du monde

- [world-design](.agents/skills/world-design/SKILL.md) : Convertir une intention courte en monde structuré, jouable et cohérent, définir périmètre et critères d'acceptation.
- [art-direction](.agents/skills/art-direction/SKILL.md) : Fixer une grammaire visuelle photoréaliste cohérente, locale et réutilisable ; produire style bible et références.
- [urban-planning](.agents/skills/urban-planning/SKILL.md) : Concevoir rues, parcelles, places, relief et réseaux de circulation crédibles, accessibles et extensibles.
- [geospatial-import](.agents/skills/geospatial-import/SKILL.md) : Transformer des données géographiques libres en plan et relief locaux, avec CRS, provenance et licences.
- [terrain-generation](.agents/skills/terrain-generation/SKILL.md) : Générer relief, surfaces au sol, routes et raccords de chunks sans ruptures ni collision défectueuse.
- [greybox](.agents/skills/greybox/SKILL.md) : Construire un niveau simplifié avant détails, tester échelle, déplacements, parcours et interactions structurelles.
- [game-design](.agents/skills/game-design/SKILL.md) : Transformer exploration en gameplay réutilisable, définir objectifs, feedback, progression et limites sans surdévelopper.

## Fabrication 3D et artistique

- [architecture](.agents/skills/architecture/SKILL.md) : Concevoir et générer bâtiments crédibles, modulaires, paramétrables, réutilisables et compatibles gameplay.
- [procedural-modelling](.agents/skills/procedural-modelling/SKILL.md) : Développer des générateurs déterministes et réutilisables, avec paramètres validés, seeds, tests et versionnage.
- [geometry-validation](.agents/skills/geometry-validation/SKILL.md) : Contrôler qualité mesh, transforms, UV, pivots, colliders et import glTF avant publication.
- [materials-pbr](.agents/skills/materials-pbr/SKILL.md) : Créer et réutiliser matériaux photoréalistes, échelle physique, maps et variantes d'usure, contrôler shader et coût.
- [vegetation](.agents/skills/vegetation/SKILL.md) : Distribuer espèces crédibles et variations naturelles, créer LOD/instancing, respecter circulation et climat.
- [street-furniture](.agents/skills/street-furniture/SKILL.md) : Peupler rues et places d'objets utiles avec logique fonctionnelle, distribution et interactions.
- [interior-design](.agents/skills/interior-design/SKILL.md) : Construire des intérieurs fonctionnels, compatibles avec enveloppe, accès, éclairage, navigation et audio.
- [environmental-storytelling](.agents/skills/environmental-storytelling/SKILL.md) : Donner au monde des traces de vie crédibles par détails motivés, cohérence locale et narration non verbale.
- [lighting](.agents/skills/lighting/SKILL.md) : Configurer soleil, ciel, exposition, ombres, éclairage intérieur et budgets adaptés au matériel.
- [weather](.agents/skills/weather/SKILL.md) : Modifier ambiance et environnement par presets/composants réversibles sans recréer la géométrie inutilement.
- [character-generation](.agents/skills/character-generation/SKILL.md) : Créer ou réutiliser personnages crédibles, riggés, compatibles animation, performance et droits.
- [character-animation](.agents/skills/character-animation/SKILL.md) : Réutiliser clips et rigs, configurer transitions, IK et animation d'interactions sans glissement ni rupture.

## Bibliothèque et versionnement

- [asset-search](.agents/skills/asset-search/SKILL.md) : Résoudre un besoin par catalogue avant création, filtrer licences, compatibilité, qualité et coût.
- [asset-acquisition](.agents/skills/asset-acquisition/SKILL.md) : Télécharger, importer et vérifier assets externes gratuits, sans dépendance payante ni risque de provenance.
- [asset-generation](.agents/skills/asset-generation/SKILL.md) : Générer uniquement les actifs absents, par script, modélisation ou modèle local/online autorisé, avec contrôle de qualité et droits.
- [asset-cataloguing](.agents/skills/asset-cataloguing/SKILL.md) : Normaliser, indexer, qualifier et publier les actifs versionnés, y compris audio, matériaux, comportements et générateurs.
- [asset-deduplication](.agents/skills/asset-deduplication/SKILL.md) : Éviter copies physiques et actifs redondants, préserver les références, provenance et historiques.
- [asset-customization](.agents/skills/asset-customization/SKILL.md) : Adapter un actif existant sans mutation du master, privilégier overrides ou dérivation minimale.
- [asset-versioning](.agents/skills/asset-versioning/SKILL.md) : Gérer versions immuables, compatibilité, lockfiles, dépendances et migrations explicites multi-jeux.
- [asset-quality-control](.agents/skills/asset-quality-control/SKILL.md) : Valider chaque actif selon catégorie avant admission dans la bibliothèque et assurer audit/revalidation.
- [library-maintenance](.agents/skills/library-maintenance/SKILL.md) : Surveiller intégrité, obsolescence, droits, stockage et backups sans supprimer actifs utilisés.
- [asset-migration](.agents/skills/asset-migration/SKILL.md) : Mettre à niveau des références d'actifs dans des jeux sélectionnés sans modifier les versions publiées ni les autres jeux.

## Moteur et gameplay

- [entity-registry](.agents/skills/entity-registry/SKILL.md) : Maintenir identités stables, hiérarchie, transform, composants, interfaces et états pour chaque élément modifiable.
- [scene-assembly](.agents/skills/scene-assembly/SKILL.md) : Transformer le monde canonique en scènes Godot et chunks indépendants, référencer prefabs et ressources au lieu de tout fusionner.
- [npc-behaviour](.agents/skills/npc-behaviour/SKILL.md) : Construire agents de jeu autonomes crédibles, navigation, routines et dialogues sans dépendre de LLM à chaque frame.
- [player-controller](.agents/skills/player-controller/SKILL.md) : Implémenter déplacement première/troisième personne, caméra, input mapping, accessibilité et collisions.
- [object-interaction](.agents/skills/object-interaction/SKILL.md) : Définir comportements réutilisables, contrats d'action, états, feedback, physique et sauvegarde.
- [vehicle-system](.agents/skills/vehicle-system/SKILL.md) : Créer véhicules réutilisables, conduite, entrée/sortie, physique et collisions si scope le demande.
- [environmental-audio](.agents/skills/environmental-audio/SKILL.md) : Créer soundscapes, SFX et musique libres, spatialiser et modifier indépendamment de la géométrie.
- [physics](.agents/skills/physics/SKILL.md) : Construire collisions efficaces, corps dynamiques et interactions stables avec unités, masses et couches cohérentes.
- [navigation](.agents/skills/navigation/SKILL.md) : Générer navmeshes régionales, routes NPC et tests d'accès, gérer invalidation locale des changements spatiaux.
- [chunk-streaming](.agents/skills/chunk-streaming/SKILL.md) : Gérer zones/chunks, chargement, LOD, raccords et modifications indépendantes pour monde extensible.
- [save-game](.agents/skills/save-game/SKILL.md) : Créer sauvegarde locale portable, versionnée, atomique et testée ; isoler monde statique et état joueur.
- [dialogue-system](.agents/skills/dialogue-system/SKILL.md) : Concevoir dialogues réutilisables, sous-titres, menus à la manette et transitions sûres avec les NPC.

## Qualité et livraison

- [performance-optimization](.agents/skills/performance-optimization/SKILL.md) : Maintenir fluidité et mémoire sur hardware cible, mesurer avant/après et prioriser corrections localisées.
- [visual-quality-assessment](.agents/skills/visual-quality-assessment/SKILL.md) : Inspecter réellement les captures, identifier défauts et produire tâches de correction ciblées, sans score fictif.
- [automated-playtesting](.agents/skills/automated-playtesting/SKILL.md) : Tester parcours, input, interactions, collisions, états et stabilité via harness déterministe et session graphique.
- [build-and-export](.agents/skills/build-and-export/SKILL.md) : Construire un exécutable indépendant du studio, verrouiller versions, packager licences et vérifier lancement.
- [licence-compliance](.agents/skills/licence-compliance/SKILL.md) : Vérifier droits de code, assets, sources GIS, modèles IA et sorties, tenir SBOM et crédits.
- [quality-gates](.agents/skills/quality-gates/SKILL.md) : Agréger preuves, verdicts et gates pour décider passage, publication, livraison partielle ou blocage.

## Modification incrémentale

- [entity-selection](.agents/skills/entity-selection/SKILL.md) : Permettre de pointer une entité à la manette et transmettre contexte exact à l'agent pour édition locale.
- [dependency-analysis](.agents/skills/dependency-analysis/SKILL.md) : Construire graphe de dépendances typées et spatiales, calculer le plus petit ensemble valide à reconstruire.
- [incremental-build](.agents/skills/incremental-build/SKILL.md) : Exécuter uniquement tâches invalidées, cache par contenu, staging et checkpoints reproductibles.
- [scene-patching](.agents/skills/scene-patching/SKILL.md) : Appliquer opérations structurées à révision canonique, contrôler préconditions, preview et commit ou rollback.
- [state-migration](.agents/skills/state-migration/SKILL.md) : Préserver sauvegardes joueur/NPC/objets lors de remplacement d'assets, mises à jour et rollback.
- [rollback-recovery](.agents/skills/rollback-recovery/SKILL.md) : Revenir à dernière révision validée, reprendre tâches, gérer annulation et crash sans corruption ni double coût.
- [regression-testing](.agents/skills/regression-testing/SKILL.md) : Garantir qu'une modification préserve zones, contrats, comportements, états et performances non concernés.

## Plateforme web et production visuelle V2

- [web-platform-architecture](.agents/skills/web-platform-architecture/SKILL.md) : Construire une plateforme web modulaire, observable et incrémentale, du navigateur aux workers.
- [web-rendering](.agents/skills/web-rendering/SKILL.md) : Configurer le rendu temps réel Three.js pour photoréalisme et qualité adaptative sur navigateur.
- [web-scene-runtime](.agents/skills/web-scene-runtime/SKILL.md) : Appliquer des révisions de scène Three.js par ID stable sans rechargement complet.
- [web-gameplay](.agents/skills/web-gameplay/SKILL.md) : Rendre une révision stable jouable via Rapier, souris, clavier et manette.
- [geocoding](.agents/skills/geocoding/SKILL.md) : Résoudre une adresse en coordonnées et AOI via source libre autorisée sans fuite de données.
- [geospatial-data-acquisition](.agents/skills/geospatial-data-acquisition/SKILL.md) : Acquérir, mettre en cache et tracer les jeux de données ouverts pour une AOI limitée.
- [real-world-reconstruction](.agents/skills/real-world-reconstruction/SKILL.md) : Transformer emprises, relief et routes observés en scène jouable enrichie et traçable.
- [geospatial-fidelity](.agents/skills/geospatial-fidelity/SKILL.md) : Mesurer séparément la fidélité aux sources et le photoréalisme de la reconstruction.
- [progressive-world-generation](.agents/skills/progressive-world-generation/SKILL.md) : Organiser les tâches pour montrer des étapes 3D réelles avant le résultat final.
- [event-streaming](.agents/skills/event-streaming/SKILL.md) : Diffuser journal durable et continu par SSE avec reconnexion, replay et contrôle d’accès.
- [scene-delta-protocol](.agents/skills/scene-delta-protocol/SKILL.md) : Définir les patches atomiques et réducteurs déterministes entre le monde canonique et le navigateur.
- [visual-production-timeline](.agents/skills/visual-production-timeline/SKILL.md) : Construire un historique visuel rejouable des révisions, comparaisons et variantes.
- [agent-visualization](.agents/skills/agent-visualization/SKILL.md) : Associer le travail réel des agents aux zones et objets visibles du monde.
- [cinematic-camera](.agents/skills/cinematic-camera/SKILL.md) : Mettre en scène les changements réels via une caméra automatique contrôlable.
- [web-asset-streaming](.agents/skills/web-asset-streaming/SKILL.md) : Livrer GLB, textures et audio par hash avec cache, priorité et contrôle mémoire.
- [interactive-world-editing](.agents/skills/interactive-world-editing/SKILL.md) : Transformer une sélection et un prompt court en patch contrôlé, réversible et local.
- [multi-tenant-isolation](.agents/skills/multi-tenant-isolation/SKILL.md) : Isoler mondes, assets, coûts, événements et workers par tenant avec droits explicites.
- [distributed-workers](.agents/skills/distributed-workers/SKILL.md) : Planifier et reprendre des tâches CPU/GPU/locales avec leases, fencing et checkpoints.
- [contabo-deployment](.agents/skills/contabo-deployment/SKILL.md) : Déployer et maintenir le studio sur VPS Contabo sans achat annexe ni GPU obligatoire.
- [platform-observability](.agents/skills/platform-observability/SKILL.md) : Mesurer et rendre visibles l’avancement, les ressources, les erreurs, les coûts et les preuves.
- [skill-runtime-integration](.agents/skills/skill-runtime-integration/SKILL.md) : Transformer une compétence documentaire en capacité exécutable versionnée et contrôlée.
- [web-acceptance-testing](.agents/skills/web-acceptance-testing/SKILL.md) : Vérifier la plateforme de bout en bout avec navigateur, fixtures, qualité et mesures réelles.

