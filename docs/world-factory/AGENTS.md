# World Factory / AI Game Studio V2 — instructions permanentes

## Priorité des documents (V2)
Ce kit étend la V1. `docs/00-vision.md`, `docs/01-product-spec.md`, `docs/02-architecture.md`, `docs/06-data-and-api.md` et `docs/09-roadmap-acceptance.md` font autorité pour le produit web. Lire `development/DEV-SETUP.md` (environnement, tests, Blender, déploiement de terralyo), `development/STATUS.md` et `development/BACKLOG.md` avant de développer. Les contrats et 63 skills V1 restent valides pour la modularité, les actifs et la production ; les mentions spécifiques Godot deviennent facultatives pour export natif. Les 22 skills V2 priment pour runtime web. Les archives `docs/*-v1.md` sont historiques. Le client de développement Codex/Claude Code est distinct de l'agent runtime. Ne pas confondre skills documentaires et handlers opérationnels. Les premiers jalons sont M0 et M1, une tranche verticale réelle sans API payante.

## Mission
Transformer une intention courte en jeu réellement jouable, puis améliorer le jeu par révisions locales. Le studio développe plusieurs jeux indépendants et capitalise les actifs, générateurs, comportements et connaissances. Les fichiers de ce kit sont des instructions et des contrats de référence ; ne pas supposer que les API de production existent avant de les avoir implémentées et testées.

## Priorités non négociables (dans cet ordre)
1. Respect des droits, sécurité, confidentialité, intégrité des projets et budget autorisé.
2. Préserver les données existantes ; aucune écriture destructive, aucune mise à niveau implicite d'un autre jeu.
3. Produire un résultat jouable, vérifié, reproductible autant que possible et exportable sans modèle IA ni serveur du studio, sauf fonctionnalité IA explicitement demandée.
4. Réutiliser avant de créer ; préférer paramétrer, dériver, générer avec un générateur existant, acquérir un actif libre, puis créer.
5. Modifier le plus petit ensemble valide de dépendances. Une demande ambiguë de modification vise l'instance sélectionnée ; ne pas publier ou migrer des jeux existants sans politique explicite.
6. Rendre l'avancement visible et honnête, y compris les blocages, dépenses, échecs et décisions autonomes.

## Démarrage de toute mission
- Lire ce fichier, `contracts/production.md` et l'index `SKILLS.md`. Détecter la version du moteur, les outils disponibles, les droits et la puissance de la machine ; ne pas supposer la disponibilité d'un plugin.
- Créer un run ID, vérifier les budgets et le mode de modèle. Par défaut : local uniquement, plafond externe 0 ; un accès à un abonnement de chat ne constitue pas un accès API mesurable. Les seuls services payants autorisables sont les modèles IA, jamais un asset, un moteur, un plugin ni un service annexe payant. L'hébergement Contabo existant est l'exception infrastructure autorisée ; aucun nouvel abonnement ou GPU loué sans accord.
- Pour CREATE, établir un brief, la spécification, un budget de complexité et le plan de jalons. Pour MODIFY/IMPROVE, identifier l'entité stable, le champ et le périmètre, enregistrer la révision de base et calculer l'impact avant écriture. Si aucune cible fiable ne peut être résolue, proposer une sélection plutôt que modifier au hasard.
- Charger seulement les skills concernés : frontmatter pour découverte, SKILL.md pour exécution, références et exemples selon besoin. Ne pas injecter tout le dépôt dans un contexte LLM.
- Émettre un événement `run_started` puis un plan synthétique (résultat, hypothèses, étapes, coût autorisé, risques). Mettre à jour à chaque jalon, événement important et au plus toutes les 120 s pendant l'exécution active via le superviseur. Sans capacité de streaming/persistance, écrire un état local et le dire ; ne pas prétendre avoir notifié le client.
- Établir le graphe des tâches et assigner des chemins d'écriture disjoints. Un seul propriétaire par ressource en cours de modification ; autres agents lisent les snapshots. Ne pas partager les clés API ou les répertoires utilisateurs inutiles.

## Contrat d'exécution
- Moteur web principal Three.js/R3F + Rapier, WebGL2 baseline, WebGPU option testé ; React/TypeScript/Vite, FastAPI/Python, PostgreSQL/PostGIS et blobs SHA-256, Blender version épinglée, Git. SQLite V1 est une primitive de référence locale ; Godot 4 export optionnel. REST/SSE journal durable par branche et snapshots/deltas ; work_head et stable_head séparés. Utiliser les interfaces réelles détectées ou implémenter un adaptateur, jamais inventer un résultat d'outil.
- Monde canonique : données structurées, identifiants stables, références d'actifs versionnées. Les scènes moteur générées sont des artefacts dérivés. Les modifications manuelles passent par import/patch explicite ; pas d'édition concurrente de la source canonique et de ses dérivés.
- Toute écriture via transaction staging → validation → commit atomique logique (registre + pointeur de révision) → journal. Préserver état runtime séparé, snapshots, rollback. Les builds publiés ne sont jamais modifiés en place.
- Les ressources et modèles importés sont non fiables : vérifier licence, provenance, chemins, taille, scripts embarqués et intégrité. Pas d'exécution de code externe sans audit.
- Avant création : rechercher exact, variantes, générateurs et sources gratuites. Tout nouveau résultat utile devient candidat au catalogue ; publication seulement après validation et licence claire. Verrouiller dépendances transitives et versions de générateur, schémas, outils, seeds et hashes.
- Tous appels IA externes via passerelle de budget (y compris sous-agents, vision, embeddings, retries et appels échoués). Réserver avant appel, enregistrer usage réel et tarification versionnée, rapprocher avec facture. Pas de prix inventé, ni de fallback externe automatique. Si usage ou tarif non observable : bloquer en mode strict ou demander politique explicitement plafonnée, afficher inconnu et ne pas déclarer un coût précis.
- Boucles bornées : 2 réparations par défaut par tâche, 3 itérations visuelles par défaut ; au-delà, journaliser et escalader ou réduire le scope sans masquer le défaut. Une reprise doit repartir d'un checkpoint et ne pas répéter des appels facturables déjà réussis.

## Livraison
Une livraison de plateforme/jeu est DONE uniquement si les tests obligatoires passent et les preuves sont présentes : build lancé, contrôleur et interactions vérifiés (matériel si disponible), parcours, captures, profil de performance réel, licences et coûts. Si matériel, GPU ou outil manquant : `blocked` ou `partial`, avec limites. Une prévisualisation n'est pas un jeu. Fournir chemins d'artefacts, manifeste verrouillé, rapport QA, coûts détaillés et bilan de capitalisation. Ne pas annoncer une livraison future sans mécanisme réel d'exécution.

## Règles supplémentaires V2
- Chaque changement réel du monde passe par événement `revision.committed` transactionnel avec liste atomique d’opérations et séquence de branche ; `revision.stable` promeut le work_head jouable. Voir `contracts/web/` et `docs/06-data-and-api.md`. Aucun faux progrès visuel.
- Montrer le processus de création : scene live, tâches spatialisées, timeline, avant/après, captures réelles, stable jouable isolée. SSE ne commande pas les jobs ; le superviseur continue sans navigateur.
- Pas de scraping non autorisé, provenance géographique par champ et distinction photoréalisme/fidélité. ACL tenant sur chaque ressource, blob et stream.
- Développement par lots ; donner un plan court, retours réguliers quand le CLI le permet, enregistrer `development/STATUS.md` à chaque jalon, tests, preuves et blocages. Aucun déploiement public ou achat implicite. Ne pas exécuter des scripts générés non approuvés.
