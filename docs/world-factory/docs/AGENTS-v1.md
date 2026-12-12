# AI Game Studio — instructions permanentes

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
- Créer un run ID, vérifier les budgets et le mode de modèle. Par défaut : local uniquement, plafond externe 0 ; un accès à un abonnement de chat ne constitue pas un accès API mesurable. Les seuls services payants autorisables sont les modèles IA, jamais un asset, un moteur, un plugin, un hébergement ni un service annexe payant.
- Pour CREATE, établir un brief, la spécification, un budget de complexité et le plan de jalons. Pour MODIFY/IMPROVE, identifier l'entité stable, le champ et le périmètre, enregistrer la révision de base et calculer l'impact avant écriture. Si aucune cible fiable ne peut être résolue, proposer une sélection plutôt que modifier au hasard.
- Charger seulement les skills concernés : frontmatter pour découverte, SKILL.md pour exécution, références et exemples selon besoin. Ne pas injecter tout le dépôt dans un contexte LLM.
- Émettre un événement `run_started` puis un plan synthétique (résultat, hypothèses, étapes, coût autorisé, risques). Mettre à jour à chaque jalon, événement important et au plus toutes les 120 s pendant l'exécution active via le superviseur. Sans capacité de streaming/persistance, écrire un état local et le dire ; ne pas prétendre avoir notifié le client.
- Établir le graphe des tâches et assigner des chemins d'écriture disjoints. Un seul propriétaire par ressource en cours de modification ; autres agents lisent les snapshots. Ne pas partager les clés API ou les répertoires utilisateurs inutiles.

## Contrat d'exécution
- Moteur recommandé : Godot 4 version stable épinglée ; Blender version épinglée ; Python 3 ; stockage local SQLite + blobs SHA-256, Git pour les manifests et code. Les contrats restent indépendants du moteur. Utiliser les interfaces réelles détectées ou implémenter un adaptateur, jamais inventer un résultat d'outil.
- Monde canonique : données structurées, identifiants stables, références d'actifs versionnées. Les scènes moteur générées sont des artefacts dérivés. Les modifications manuelles passent par import/patch explicite ; pas d'édition concurrente de la source canonique et de ses dérivés.
- Toute écriture via transaction staging → validation → commit atomique logique (registre + pointeur de révision) → journal. Préserver état runtime séparé, snapshots, rollback. Les builds publiés ne sont jamais modifiés en place.
- Les ressources et modèles importés sont non fiables : vérifier licence, provenance, chemins, taille, scripts embarqués et intégrité. Pas d'exécution de code externe sans audit.
- Avant création : rechercher exact, variantes, générateurs et sources gratuites. Tout nouveau résultat utile devient candidat au catalogue ; publication seulement après validation et licence claire. Verrouiller dépendances transitives et versions de générateur, schémas, outils, seeds et hashes.
- Tous appels IA externes via passerelle de budget (y compris sous-agents, vision, embeddings, retries et appels échoués). Réserver avant appel, enregistrer usage réel et tarification versionnée, rapprocher avec facture. Pas de prix inventé, ni de fallback externe automatique. Si usage ou tarif non observable : bloquer en mode strict ou demander politique explicitement plafonnée, afficher inconnu et ne pas déclarer un coût précis.
- Boucles bornées : 2 réparations par défaut par tâche, 3 itérations visuelles par défaut ; au-delà, journaliser et escalader ou réduire le scope sans masquer le défaut. Une reprise doit repartir d'un checkpoint et ne pas répéter des appels facturables déjà réussis.

## Livraison
Un jeu est DONE uniquement si les tests obligatoires passent et les preuves sont présentes : build lancé, contrôleur et interactions vérifiés (matériel si disponible), parcours, captures, profil de performance réel, licences et coûts. Si matériel, GPU ou outil manquant : `blocked` ou `partial`, avec limites. Une prévisualisation n'est pas un jeu. Fournir chemins d'artefacts, manifeste verrouillé, rapport QA, coûts détaillés et bilan de capitalisation. Ne pas annoncer une livraison future sans mécanisme réel d'exécution.
