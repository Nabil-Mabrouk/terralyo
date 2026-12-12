---
name: interior-design
description: "Construire des intérieurs fonctionnels, compatibles avec enveloppe, accès, éclairage, navigation et audio."
---

# Intérieurs accessibles

## Activation et mission
Construire des intérieurs fonctionnels, compatibles avec enveloppe, accès, éclairage, navigation et audio.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
footprint, niveaux, portes/fenêtres, fonction, style, meubles, caméra, budgets.

## Livrables attendus
sous-scène intérieure, pièces, sockets, meubles, nav/collision et audio zones.

## Procédure opérationnelle
1. Définir plan de pièce, circulation, épaisseur murs et planchers, entrée/sortie, fenêtres alignées façade et niveaux. Ne pas déclarer accessible un décor fermé.
2. Utiliser assets/prefabs meubles adaptés à usage, dimensions et échelle ; placer selon ergonomie et dégagements capsule. Prévoir interactions et volumes d'activation.
3. Générer lumière naturelle cohérente, lumière locale et matériaux, occlusion/portails ; audio zones/reverb, transitions sans coupure.
4. Définir chunk ou chargement intérieur, préserver extérieur et socket porte ; gérer état ouvert/fermé, nav et culling. Tester entrée, sortie, escaliers, clipping caméra et collision.
5. Rendre vues depuis entrée, fond et fenêtre, écouter ambience ; mesurer performance dans transition. Enregistrer intérieur comme prefab réutilisable si générique.

## Critères d’acceptation et tests
Accès réel, pas de chevauchement avec enveloppe, toutes sorties testées, lumière/son cohérents, aucun trou visible.

## Échecs et stratégies de récupération
Fenêtre ne correspond pas → corriger sockets ; mobilier bloque sortie → repositionner local ; intérieur coûteux → culling/LOD.

## Exemple de mission
Café 25 m², comptoir, tables, porte pivotante, éclairage chaud et sons localisés.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

