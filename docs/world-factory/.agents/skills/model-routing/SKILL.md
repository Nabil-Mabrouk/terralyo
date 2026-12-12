---
name: model-routing
description: "Choisir un modèle local ou externe autorisé en fonction de la tâche, des capacités et du budget, sans fallback payant implicite."
---

# Routage des modèles IA

## Activation et mission
Choisir un modèle local ou externe autorisé en fonction de la tâche, des capacités et du budget, sans fallback payant implicite.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
tâche, capacité requise (code/vision/audio), modèle et canal disponibles, limites tokens, tarif, consentement et réservations.

## Livrables attendus
décision de routage motivée, contexte minimal, demande bornée et usage normalisé.

## Procédure opérationnelle
1. Détecter scripts capables de résoudre la tâche avant LLM ; sélectionner le plus petit modèle local qui satisfait les tests. Ne pas traiter Astra/Claude comme identifiants API : résoudre la disponibilité, les quotas, le canal de facturation et le modèle exact.
2. Séparer tâches de jugement, code, vision, extraction. Tester sur 3 cas représentatifs de la compétence ; comparer qualité, latence, coût et taux de réparation plutôt que taille seule.
3. Construire contexte avec brief utile, manifest ciblé, extraits de skill, résultat des tests et limites ; ne pas charger l'ensemble du monde. Réduire images à ROI utile sans perdre détails critiques.
4. Pour externe, vérifier mode, consentement, modèle exact, tarif et borne de coût ; obtenir réservation atomique avant d'appeler. Limiter output, profondeur et outils ; router les sous-agents par la même passerelle.
5. Réutiliser résultat en cache si hash des entrées, modèle, paramètres et contrats identiques et résultat encore valide. Sur refus/panne, ne pas basculer en ligne automatiquement ; local ou blocage expliqué.
6. Enregistrer IDs, version modèle, durée, usage, raison, résultat, coût et éventuelle incertitude. Libérer GPU entre inférence, rendu et génération sur petite VRAM.

## Critères d’acceptation et tests
LOCAL_ONLY ne produit aucun appel distant ; test refus de budget, modèle inconnu, appel vision coûteux ; aucun secret dans prompt ou log.

## Échecs et stratégies de récupération
Modèle faible boucle → simplifier la tâche et fournir test ; canal chat non mesurable → interdire strict ou signaler forfait et coût inconnu avec autorisation distincte.

## Exemple de mission
Réparer un pivot de porte avec Python ; réserver modèle externe vision uniquement après échec du critique local et avec plafond disponible.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [budget](../../../contracts/budget.md)
- [production](../../../contracts/production.md)

Compétences connexes : [ai-cost-accounting](../ai-cost-accounting/SKILL.md), [security-sandbox](../security-sandbox/SKILL.md), [toolchain-integration](../toolchain-integration/SKILL.md).

- [config/studio.example.json](../../../config/studio.example.json)
- [examples/rates.synthetic.json](../../../examples/rates.synthetic.json)
