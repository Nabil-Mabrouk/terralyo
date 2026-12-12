# World Factory — vision et principes V2

## Produit
World Factory est le nom de travail, non une marque définitive. Une plateforme web transforme une adresse, un court prompt, ou les deux en un monde 3D explorable et interactif. La création elle-même est un produit : l'utilisateur voit les étapes et corrections réelles, les agents, les coûts et les décisions. L'objectif est une scène photoréaliste crédible, pas une simple carte extrudée, une image fixe ou une vidéo de construction. Le rendu interactif se fait sur le GPU du navigateur. Les agents produisent et assemblent les ressources sur le serveur et les workers autorisés.

## Deux piliers à égale importance
- **Expérience de création** : premiers volumes réels visibles rapidement, représentation incrémentale, événements durables, suivi spatial des tâches, timeline rejouable, comparaison entre versions, explications factuelles et coût de chaque opération. Ne jamais fabriquer une progression, une capture ou un agent fictif dans un run réel. Les animations de présentation peuvent lisser une transition déjà réelle, jamais suggérer un travail inexistant.
- **Qualité du monde** : dimensions et matériaux crédibles, richesse des détails, lumière naturelle, continuité et interactivité. Les résultats intermédiaires peuvent être imparfaits, mais la révision publiée doit satisfaire des critères techniques et visuels distincts. Distinguer photoréalisme et fidélité géographique ; une façade plausible n'est pas une façade observée.

## Règles fondatrices
1. Réutiliser avant de créer. Chercher exact, variante, générateur, source libre, puis produire un nouvel actif. Enregistrer tout résultat utile en candidat, publier après droits et QA ; les projets restent indépendants et pinning transitif obligatoire.
2. Modifier le plus petit ensemble valide ; un bâtiment, un composant, une texture, un son ou une interaction sont adressables. Calculer dépendances spatiales et typées, protéger versions stables et état joueur. Pas de reconstruction totale par défaut.
3. L'IA décide de la création, pas de l'intégrité : outils déterministes et contrats valident et appliquent les modifications. Aucun JavaScript ou Python proposé par un modèle n'est exécuté dans le navigateur ou l'API.
4. Ne payer que les modèles IA explicitement autorisés ; l'hébergement Contabo existant constitue l'infrastructure acceptée. Pas de SaaS annexe, API géographique payante, asset payant, CDN payant ou GPU loué sans changement explicite de politique. Le plafond IA initial est zéro. Les logiciels doivent être gratuits et licences vérifiées, sans confondre coût et droits de redistribution.
5. Autonomie contrôlée : prompt minimal ; l'orchestrateur choisit des valeurs par défaut explicites, rend visibles les hypothèses, demande une décision uniquement si l'ambiguïté change le périmètre, la sécurité, le budget ou les droits.
6. Longues missions résilientes : processus serveur indépendant du navigateur et des modèles, checkpoints, heartbeat 30 s, résumé maximum 120 s pendant un run, alerte immédiate. Pause/reprise/annulation ; budget persistant ; pas de double publication ou paiement.
7. Montrer la vérité. Une zone inconnue reste marquée inconnue ; un test non exécuté reste non exécuté ; un coût non mesurable reste inconnu. Ne pas garantir une ville parfaitement identique à la réalité à partir de la seule adresse.
8. Les données, assets, prompts et états personnels restent isolés par projet et tenant. Un actif privé n'est pas automatiquement partagé avec d'autres utilisateurs ; la déduplication physique ne donne jamais des droits d'accès.

## Public et trajectoire
MVP : créateur individuel, un monde de 100×100 m (5–10 bâtiments), exploration à la première personne, quelques portes, objets et sons, desktop navigateur, un projet privé à la fois. Prévoir un second utilisateur de test pour l'isolation. Galerie, partage public, export offline, monde étendu, NPC avancés, marketplace, VR et multijoueur sont des phases ultérieures. Aucun objectif GTA-level garanti. Construire une tranche verticale réelle puis enrichir.

## Commandes utilisateur cibles
CREATE « village de pêcheurs méditerranéen au coucher du soleil » ; CREATE_ADDRESS « 10 rue ... » + rayon ; TRANSFORM « en hiver » ; MODIFY « rends cette façade plus crédible » (sélection UI) ; EXTEND « ajoute un parc » ; FORK révision + nom ; BUILD révision stable ; UNDO révision par nouveau commit. Les commandes de modification ne régénèrent pas une scène entière.

## Mesure du succès
- Un premier monde est réellement visualisable, pas uniquement un plan, puis devient jouable avant la fin des raffinements.
- Le navigateur reçoit des changements réels et conserve la caméra, l'identité des objets et les ressources intactes.
- Une modification matériau ou audio ne reconstruit pas les géométries ni les autres jeux ; preuve par hashes et journal de tâches.
- Un second monde réutilise des actifs vérifiés et un générateur sans changer le premier.
- Un run survit à la déconnexion ; reprise du flux sans lacune, possibilité de revenir à une révision validée.
- Un budget zéro ne provoque aucun appel externe facturable ; coût exact calculé seulement lorsque les métriques et prix sont connus, rapprochement ultérieur.
- Une évaluation visuelle multi-vue et un test physique/navigation documentent le niveau réellement atteint.
