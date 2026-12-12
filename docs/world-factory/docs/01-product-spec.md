# Spécification fonctionnelle

## Acteurs
Visiteur : découvre une démonstration explicitement identifiée. Créateur connecté : crée, observe, teste, modifie ses mondes et fixe un budget. Administrateur : configure fournisseurs, sources autorisées, quotas, workers, comptes et actifs publics validés. Worker : identité technique dédiée à la récupération de tâches et à l'envoi d'artefacts ; pas d'accès administrateur. Un joueur invité en lecture seule n'a accès qu'à une révision publiée explicitement partagée (phase ultérieure).

## Parcours principaux
### F01 Création
Accueil plein écran avec champ unique « Décris un monde ou saisis une adresse », mode auto/proposé modifiable (imaginaire, adresse, transformation), budget 0 par défaut, bouton Créer. Pour adresse : afficher candidats géocodés, rayon (50 m par défaut soit environ 100 m de diamètre ; cap initial 100 m), carte et source. Demander confirmation si adresse ambiguë, jamais deviner le point. Une adresse n'est pas une coordonnée exacte avant géocodage. Pour prompt : afficher brief interprété avec style, période, météo, dimension et limites. Permettre l'ajustement sans formulaire obligatoire. Une fois lancé, créer world et run via idempotency key ; réponse immédiate, ouverture du studio. Aucun traitement long dans requête HTTP.

### F02 Studio Live Build
Viewport 3D central à partir d'une scène vide ou terrain ; placeholder explicite en attendant les vraies données. Barre haute : projet, statut, pause/reprise/cancel, coût, accès mode jeu. Panneau gauche : arbre par district/chunk/entité, filtres par type, état, provenance et recherche. Panneau droite : inspecteur de sélection, tâches actives, artefacts, défauts qualité, décisions et budget. Bas : timeline révisions, miniatures, événements et comparaison. Sur écran étroit : tiroirs accessibles et scène prioritaire. Les panneaux ne couvrent pas les actions de jeu. Aucun faux log dans une session réelle.

### F03 Observation du travail
Modes libre (orbit, pan, zoom), Follow Agent (cadre l'AABB de la tâche active), réalisateur (sélection de changements significatifs réellement publiés), inspection (raycast sur entité). Suivre une tâche seulement si elle a une cible spatiale ; pour tâche globale afficher overlay textuel. Couleurs par rôle, mais label et icône accessibles. Une tâche non spatiale ne doit pas provoquer de mouvement arbitraire. User override immédiat ; respecter reduced motion, pas de mouvement forcé en mode jeu. Les résultats intermédiaires en staging sont marqués « prévisualisation », les résultats validés en stable. Afficher l'échec, la correction et les preuves, pas seulement la réussite.

### F04 Historique
Timeline ancrée sur revision_id, avec timestamps, état (preview/validée/rejetée), raisons et métriques. Slider de lecture par révision, pause et retour au direct. Un utilisateur en historique ne suit pas les patches live ; badge « N nouvelles révisions » ; reprise par snapshot si retard. Comparaison avant/après depuis caméra identique, sélection de même ID, éclairage comparable si possible. Vue side-by-side ou wipe. Le replay reconstruit les versions conservées à partir de snapshots + deltas réels ; les événements non visuels sont filtrables. Les révisions publiées restent immuables. Une révision supprimée selon rétention doit être explicitement indisponible, jamais reconstruite silencieusement avec des assets récents.

### F05 Jouer
Basculer sur la dernière stable jouable (si aucune, message explicite). Spawn sûr, mouvements clavier/souris + manette, collision, gravité, interaction contextuelle (ouvrir/fermer, prendre ou activer), audio spatial, pause. Pointer lock demandé par action utilisateur ; Escape libère. Gamepad API polling en frame, deadzone 0,15 configurable, sticks séparés déplacement/regard, remapping, fallback clavier. Par défaut : A/confirm interaction, B/cancel, X pickup, Y jump, gâchette droite sprint. Ne pas présumer du layout matériel ; afficher mapping détecté et tester manette réelle. AudioContext débloqué par geste utilisateur, volume mute global. Aucune hot-swap dangereuse en mode jeu : signaler nouvelle stable, adopter à pause/chargement avec validation spawn et migration. Le mode jouer est un environnement exploratoire, pas un jeu narratif complet au MVP.

### F06 Walk & Edit
Sélection raycast dans monde stable ou preview identifiée ; inspecteur montre ID, version, catégorie, source, licences, paramètres éditables, composants et QA. Le prompt « améliore ceci » inclut world_id, branch_id, base_revision, entity_id, component et screenshot si disponible. Scope instance par défaut, projet/library/migration seulement explicites. Le serveur prépare patch et impact, vérifie base, limite de coût et autorisations, lance un run ciblé. Prévisualiser le diff ; commit atomique si tests passent. Aucun changement de position du joueur, de voisinage ou des autres jeux hors impact. Annulation par nouvelle révision inverse, pas réécriture du passé. Si l'objet a été supprimé ou base périmée, conflit 409, proposer refresh/rebase explicite.

### F07 Bibliothèque
Catalogue filtrable par catégorie, tags, dimensions, style, triangle budget, provenance, licence, statut, comportements, coût de réemploi. Détails : preview, source éditable si autorisée, versions, dépendances, variantes, projets autorisés consommateurs, métriques. Import manuel libre vérifié et quarantainé. Publier candidat validé sous nouvelle version ; aucun overwrite. Bibliothèque privée tenant, partage studio public seulement si autorisé par propriétaire et licence. En production catalogue accessible aux agents via search/reuse, pas par listing global de fichiers.

### F08 Coûts et reporting
Avant lancement, budget explicite et mode local/hybride/online plafonné ; désactivé si modèle externe non configuré. Présenter coût calculé, réservé, inconnu, facturé et restant, en devise unique par run (conversions éventuelles datées et séparées). Détailler par provider, modèle, rôle, tâche, asset, itération. Afficher alertes 50/80/95 %, blocage dur avant nouvel appel. Un abandon n'efface pas un coût. Temps d'exécution, réutilisation, tâches acceptées, blocages, captures. Superviseur indépendant ; si worker muet, état silencieux et dernier heartbeat distinct. Ne pas afficher un ETA sans données comparables.

### F09 Gestion projets
Liste projets privés, dernières révisions stables, miniatures réelles, coûts agrégés, run actif, reprise. Fork de révision avec références immuables et nouveaux IDs monde/branche ; pas de copie des blobs. Suppression projet logique, GC après rétention et vérification de toutes références. Partage public futur opt-in, révocable, attribution obligatoire.

### F10 Administration
Gestion des comptes, workers (capabilités, charge, versions, liveness), quotas, stockage, configuration sources/licences, modèle et rate card, rapprochement factures, audit. Accès admin séparé. Aucun secret visible dans front, logs, exports, prompts ou fixtures. Ne pas accepter les clés fournisseur des utilisateurs par simple formulaire avant politique sécurité dédiée.

## États et erreurs
Run : queued, planning, running, pausing, paused, cancelling, cancelled, succeeded, partial, blocked, failed. Task : queued, running, validating, succeeded, failed, blocked, skipped, cancelled. Status preview/validated/rejected d'une révision indépendant du run. Transitions persistées, commandes idempotentes, pas de terminal→running ; reprendre par run enfant/checkpoint lorsque terminal. Informer des raisons (GPU indisponible, quota source, licence inconnue, budget insuffisant, données géographiques absentes, WebGL incompatible) et proposer repli. Aucun spinner sans texte d'état. Le résultat partiel stable demeure accessible.

## Hors MVP
Génération de ville entière, réseau multijoueur, reconstruction exacte des intérieurs réels, textures de Street View sans droits, génération vidéo, diffusion vidéo cloud gaming, facturation utilisateurs, exposition publique anonyme de créations, chatbot NPC payant en jeu, marketplace, édition collaborative. Les skills existants restent utilisables progressivement.
