# Décisions de design du projet

Consigner ici les décisions qui ne sont pas déductibles des fichiers : audience,
preuves disponibles, raisons des changements, compromis et résultats de revue.
Les règles du style sont dans `design/styles/`. Ne pas recopier leur contenu ici.

## 2026-12-12 — Landing terralyo (M1)
- Audience : premiers utilisateurs et créateurs curieux ; le produit n'est pas ouvert, d'où le badge « En développement » et la capture d'email comme seul appel à l'action.
- Style conservé : `legacy` / skin `clean` du brief (« landing classique, sans effets 3D »). La 3D est montrée par une vraie capture du studio (`frontend/public/media/live-build.png`, issue du test E2E M1), pas par une illustration.
- Ton : aucune promesse non tenue. Les retouches locales sont annoncées « Prévu », la FAQ dit que l'essai n'est pas ouvert et que la fidélité à une adresse n'est pas encore là.
- SEO : description dans `<SEO>` (`LANDING_DESCRIPTION` de `frontend/src/pages/Landing.tsx`) ; `project.description` des réponses Copier reste à l'opérateur.
- Revue : captures 1440 et 390 px dans `docs/world-factory/development/evidence/M1/`, pas de débordement horizontal (vérifié par le test).
