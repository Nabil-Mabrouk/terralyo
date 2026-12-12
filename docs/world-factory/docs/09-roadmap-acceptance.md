# Roadmap exécutable et critères de réception

Livrer en tranches verticales, une branche Git par lot si autorisé. Ne pas générer le système entier sans preuve. Chaque lot a commandes réelles, tests, capture si visuel, mesure, limitations et mise à jour `development/STATUS.md`. Budget externe zéro pour fixtures. Ne pas annoncer jalon terminé si tests non exécutés. Agent implémente la liste dans `development/BACKLOG.md` et tient ADR pour tout changement important.

| Jalon | Livrable concret | Gate obligatoire |
|---|---|---|
| M0 | Preflight, repo, apps minimales, dépendances verrouillées, contrats et tests CI | Test kit, build web/API, health, profil machine, 0 appels externes |
| M1 | Live Build de fixture déterministe réelle : 5 volumes et route, changements asynchrones, viewport, événements durables | Au moins 3 modifications distinctes réellement visibles, screenshot E2E, pause/reconnexion et replay identique, aucune image simulée |
| M2 | Catalogue CAS, versions/lockfiles/ACL, world registry, patches | Dedup hash, 2 mondes, version immutable, changement local matériau/audio, hashes hors scope, conflit 409, rollback |
| M3 | Supervisor, run/task DAG et worker CPU, coût et model gateway local/mocks | Heartbeat worker silencieux, 120s résumé, cancel/resume, crash recovery, concurrent budget 0/limite, provider timeout |
| M4 | Runtime jouable, Rapier, inputs, interactions et stable head | Spawn, 5 bâtiments, collision mur, ouverture porte, objet et son, caméra/manette réelle si possible, mode play stable pendant build |
| M5 | Générateurs Blender, matériaux, végétation, lighting et catalogue enrichi | GLB sources + manifest, calibration 1m, 4 vues réelles, cible perf mesurée, 3 itérations QA locales |
| M6 | Adresse→monde France + provenance | Fixture offline, adresse réelle autorisée, CRS, emprises, classification source, fallback et attribution |
| M7 | Agent runtime minimal (local ou payant explicitement autorisé), prompt CREATE/MODIFY | Structured plan, reuse-first, bounded loop, usage compté, aucune exécution shell arbitraire |
| M8 | UX complète : timeline, Follow Agent, camera réalisateur, Walk & Edit, budget | User flow complet, caméra comparée, historique stable, source réelle visible, keyboard/accessibility |
| M9 | Contabo staging puis prod autorisée, auth/isolation, backups, observability | TLS/health, tenant tests, restore test, smoke sur VPS, aucune dépense annexe |
| M10 | Second monde indépendant, bench comparatif et export web | Mesure réemploi/coûts, patch 1 bâtiment et audio, pinned old world intact, export statique jouable sans IA (si demandé) |

## Tests d'acceptation transversaux (IDs stables)
- AT-01 Prompt court : CREATE fixture 100×100 m, run visible sans token payant ; brief, terrain/volumes/matériaux réels et événements, screenshot par milestone.
- AT-02 Adresse : fixture géographique source contrôlée ; CRS et origine exacts, adresse ambiguë choix, provenance par champ ; test réelle source autorisée à part.
- AT-03 Live delta : mêmes IDs, caméra préservée, swap atomique, aucune reconstruction totale ; latence commit→receive p95 <2s LAN hors blob, mesurer et signaler profil.
- AT-04 Reconnexion : couper réseau après seq N, produire events, reconnect sans perte/duplication ; cursor trop vieux snapshot ; gap détecté, replay déterministe, timeline isolée du live.
- AT-05 Interruption : redémarrer API et worker sur checkpoint, reprendre sans double commit/coût ; heartbeat 30s et résumé <=120s durant run, failure status explicite.
- AT-06 Reuse : deux mondes partagent blob et ref, nouvelle version non propagée à ancien ; usage/reuse par assets uniques et instances distincts.
- AT-07 Patch matériau : 1 entity override, mesh/collision/nav hashes inchangés si pas impact géométrique, voisinage/other world non touchés. Audio : aucun Blender invocation. Geometry : invalidation typée/spatiale justifiée.
- AT-08 Concurrence : stale base 409, fence expiré résultat rejeté, duplicate POST même réponse, idem différent hash conflit ; publication atomique event+revision ; rollback nouveau commit.
- AT-09 Jouer : physique pas de traversée mur ni chute terrain, porte ouverte/fermée, interaction feedback, audio spatial, clavier/manette ; test matériel explicitement non fait si absent ; stable head isolé des previews.
- AT-10 QA : captures réelles de quatre angles, issue, correction locale, avant/après, itérations bornées, meilleure version stable, scores non substituts aux tests. Aucun défaut masqué.
- AT-11 Budget : local only mock provider non appelé, réservations concurrentes, usage inconnue, tarif absent, overrun, facture tardive, coût par tâche/run/asset. Non-LLM paid service refusé.
- AT-12 Security : tenant A ne lit pas B même avec hash/id, CSRF, session expirée, SSRF, unsafe glTF, oversized uploads, command injection ; logs sans secrets.
- AT-13 Perf : profil hardware/browser, 1080p cible 30fps et 1% low 24fps, poids chargés, p95 frame, memory/repeated edits, absence de contexte GPU perdu ; résultats réels, si échec downgrade ou partial.
- AT-14 Déploiement : restore backup DB+CAS, health et TLS, quota et disk alarm, rollback testé staging ; pas de suppression destructive.
- AT-15 Expérience : mode Follow Agent suit vraie task, camera user override, reduced motion, timeline live/replay, sélection stable, coût actualisé, screen reader progression ; vérifier UI 1440×900 et 1280×720.
- AT-16 Export : manifest pinning + assets + runtime version et attribution, aucune clé API, jouable hors serveur pour export offline explicitement livré ; smoke réel.

## Politique de preuve
Chaque AT a status pass/fail/not_run/blocked, command, date UTC, environnement, artifact paths, métrique attendue/obtenue, cause et corrective action. Les fixtures déterministes ne prouvent pas photoréalisme d'un monde réel. Première production doit viser qualité crédible d'un quartier réduit, pas GTA. L'agent indique blocages matériels, modèles et sources. Autorisation manuelle avant déploiement public, coût, opérations destructives ou secrets.
