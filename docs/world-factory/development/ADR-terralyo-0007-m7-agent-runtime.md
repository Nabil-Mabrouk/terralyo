# ADR-terralyo-0007 — Agent runtime minimal : registre de skills, prompt → brief → plan, modèle payant via le llm-proxy (M7, accepté, 2026-12-14)

## Contexte
La gate M7 (docs/09-roadmap-acceptance.md) exige un agent runtime minimal, local ou payant explicitement autorisé, avec des prompts CREATE et MODIFY. Ses critères :
- plan structuré ;
- réemploi d'abord ;
- boucle bornée ;
- usage compté ;
- aucune exécution shell arbitraire.

Le backlog en tire trois tickets :
- **D033** : manifestes de skills, handlers approuvés, validation par schéma ; un skill désactivé fait échouer le plan ;
- **D034** : prompt → brief → DAG, routeur de modèles structuré, cache et périmètre ;
- **D035** : critique visuelle par un agent, avec relance bornée.

Le châssis interdit toute clé de fournisseur dans le projet : tout appel passe par le `llm-proxy` de la flotte, avec `LLM_PROXY_URL` et `LLM_PROXY_TOKEN` posés par l'opérateur. Ce jeton propre au projet porte son budget et sa liste de modèles. Le propriétaire les a configurés sur le serveur ; le chemin a été testé par l'agent du châssis.

La passerelle de la M3 (`gateway.py`) est déjà le seul chemin vers un modèle. Elle réserve le budget avant l'appel, sur une borne haute, et bloque quand l'usage est inconnu.

## Décisions

### 1. Registre de skills (D033)
- Chaque handler est un skill approuvé, avec un manifeste conforme à `skill-manifest.schema.json` (`planner/skills.py`). `GET /api/wf/v1/skills` les liste.
- `runs.add_run` refuse tout plan qui nomme :
  - un skill inconnu (`skill_unknown`) ;
  - un skill désactivé par `WF_DISABLED_SKILLS` (`skill_disabled`) ;
  - un skill sans handler local, sauf ceux exécutés par les agents distants Blender ou navigateur (`skill_unimplemented`).
- Seuls les skills dont `paid_model_allowed` est vrai peuvent atteindre un modèle non local. Aujourd'hui, ce sont `agent.brief` et le diagnostic `diag.model`. La passerelle refuse les autres (`skill_not_paid`) sans appeler le fournisseur.
- Un modèle ne nomme jamais de code à exécuter. Il remplit un brief, et le plan est composé côté serveur à partir du registre.

### 2. Prompt → brief → plan (D034)
- **Brief.** `brief.schema.json` ne contient que ce que le générateur de village sait faire :
  - de 3 à 8 bâtiments ;
  - de 1 à 6 étages ;
  - toits à deux pans, plats ou mélangés ;
  - enduits ocre, crème, rose, gris ou brique ;
  - matin, après-midi ou coucher de soleil.

  Tout le reste va dans `unsupported`, et les choix par défaut dans `assumptions`. L'interface affiche les deux : rien n'est inventé ni ignoré en silence.
- **Plan.** `agent.brief`, puis les étapes du générateur (terrain, volumes, toits, enduits), puis le gameplay et la gate jouable. Le générateur lit les paramètres du brief stocké sur le monde (`world.brief.params`).
- **Mondes existants.** Sans `interpret`, le bloc de démonstration M1 reste identique octet pour octet. Les mondes existants, les E2E M1 à M5 et l'enrichissement Blender ne changent donc pas.
- **Deux interprètes.** Les deux passent par la passerelle et ont chacun une ligne de ledger :
  - `local-rules/brief-fr@1` lit des mots-clés en français. Il est déterministe, gratuit, et c'est le choix par défaut.
  - `llm-proxy/<modèle>` reçoit le schéma en `response_format` (`json_schema`). Le prompt de l'utilisateur lui est cité comme donnée, entre délimiteurs, avec la consigne d'ignorer toute instruction qu'il contiendrait.
- **Boucle bornée.** Un appel, puis au plus 2 réparations (`WF_AGENT_MAX_REPAIRS`), chacune étant une étape de passerelle idempotente (rejouée et non repayée en cas de reprise). Si aucune réponse n'est valide, l'interprète local décide et le brief le dit.
- **Repli local explicite.** Il s'applique quand l'appel payant est refusé avant tout travail facturable :
  - pas de tarif ;
  - budget du run ou du tenant dépassé ;
  - budget du jeton épuisé (`budget_exceeded` renvoyé par le proxy) ;
  - toute autre réponse 4xx du proxy.

  Un usage inconnu ou un délai dépassé sur un appel déjà parti restent bloquants : l'argent est peut-être dépensé, et c'est à un humain de décider (règle de la M3).

### 3. Adaptateur llm-proxy et tarifs
- **Activation.** `planner/proxy.py` n'est enregistré que si `LLM_PROXY_URL` et `LLM_PROXY_TOKEN` existent. Il appelle `POST /v1/chat/completions`.
- **Usage.** Celui de l'API OpenAI se ventile en trois postes : entrée non cachée, entrée cachée et sortie. Une écriture de cache n'est pas tarifée : elle donne un usage inconnu, jamais 0.
- **Modèles.** La source de vérité est `GET /v1/models`. Aucun modèle n'est codé en dur.
- **Tarifs.**
  - Ils viennent de `GET /v1/model/info`, les prix publiés par le proxy pour chaque jeton. Ils deviennent des cartes datées `wf_model_rates`, de source `llm-proxy GET /v1/model/info`, avec date de relève. Un changement de prix clôt la carte précédente.
  - Un modèle sans prix publié n'a pas de carte : la passerelle le refuse (`rate_missing`). Aucun prix n'est deviné.
- **Budget du jeton.** `GET /key/info` en donne la dépense et le plafond, affichés dans le studio.
- **Route d'état.** `GET /api/wf/v1/ai/status` (rôle d'écriture) indique si le proxy est configuré et joignable, liste les modèles avec leur statut tarifé, donne le budget du jeton et les plafonds. Les tarifs sont synchronisés à chaque appel de cette route.

### 4. Autorisation et plafonds
- **Autorisation explicite.** Un appel payant exige un mode plafonné (`HYBRID_CAPPED`), un modèle et un plafond en USD strictement positif, au plus `WF_RUN_BUDGET_MAX` (2 USD par défaut). Le studio affiche ce plafond, prérempli à 0,20 USD, avant la création.
- **Plafond du tenant.** `WF_TENANT_BUDGET_CAP` vaut 10 USD par défaut (il valait 0 avant la M7).
- **Plafond absolu.** C'est le budget du jeton du proxy, fixé par l'opérateur.
- **Avant chaque appel.** La réservation porte sur une borne haute : un token d'entrée pour 2 caractères (une marge large, le ratio réel étant d'environ 3,5 à 4), plus `WF_AGENT_MAX_OUTPUT_TOKENS` (1200) en sortie.

## Conséquences
- Un prompt pilote réellement le monde, dans les limites du générateur, qui sont affichées. La M7 ne crée pas de nouveaux types d'objets (tours, ports, arbres…) : c'est le rôle des futures pièces paramétriques.
- Pas encore livré :
  - **MODIFY par modèle** : les retouches restent interprétées par `local-rules/intent-fr@1` (M2) ;
  - **D035, la critique visuelle par un modèle de vision** ;
  - **le cache des briefs par prompt** : la passerelle ne rejoue que les appels d'une même tâche.
- Non vérifié contre le vrai proxy depuis ce poste, qui ne le joint pas (réseau interne du serveur). Les tests reproduisent ses formats (OpenAI et LiteLLM). Deux points restent à confirmer en production sur `/ai/status` :
  - le jeton du projet a accès à `/v1/model/info`, sans quoi tous les modèles sont refusés faute de tarif ;
  - les modèles acceptent `response_format: json_schema`, sans quoi les réparations bornées puis le repli local s'appliquent.
