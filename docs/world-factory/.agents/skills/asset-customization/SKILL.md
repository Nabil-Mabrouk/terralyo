---
name: asset-customization
description: "Adapter un actif existant sans mutation du master, privilégier overrides ou dérivation minimale."
---

# Variantes et personnalisation

## Activation et mission
Adapter un actif existant sans mutation du master, privilégier overrides ou dérivation minimale.

Cette compétence s’applique à une tâche identifiée dans un run. Respecter AGENTS.md et la révision de base ; si l’outil cible n’existe pas, implémenter/tester l’adaptateur ou signaler un blocage. Ne pas simuler un résultat.

## Entrées requises
asset@version, instance, changement, paramètres exposés, scope, dépendances.

## Livrables attendus
override d'instance ou variante candidate, patch et validation ciblée.

## Procédure opérationnelle
1. Comparer demande avec schéma de paramètres et interfaces ; distinguer apparence, géométrie, comportement et état runtime. Pour couleur/usure simple, override de matériau local.
2. Si override impossible, utiliser générateur versionné avec paramètres modifiés ; conserver base et seed. Si modification manuelle, fork source en staging et tracer parent.
3. Valider limites, pivots, sockets, collision et shaders ; matériau Godot partagé ne doit pas être muté pour une seule instance (dupliquer ressource locale ou paramètre par instance).
4. Calculer invalidation minimale ; réutiliser blobs inchangés, tests ciblés et voisins. Enregistrer version/variant uniquement si résultat générique réutilisable et validé.
5. Appliquer patch scope instance par défaut ; ne pas mettre à niveau autres instances/jeux. Prévisualiser et fournir rollback.

## Critères d’acceptation et tests
Master et autres instances inchangés, hashes hors impact identiques, comportement/sockets préservés ou migration explicite.

## Échecs et stratégies de récupération
Override change tous objets → isoler ressource ; matériau incompatible shader → adapter variante ; changement d'empreinte → passer dépendances spatial/nav.

## Exemple de mission
Porte bleue : instance override ; nouvelle arche modifie mesh, collider et socket de cadre, nouvelle variante.

## Traces à produire
- Émettre tâche démarrée, jalons/progression et résultat avec `run_id`, `task_id`, révision et preuves.
- Journaliser entrées (références/hashes), sorties, choix, exceptions, durée et coût IA éventuel ; ne jamais inclure les secrets.
- Vérifier critères ci-dessus, publier un statut explicite et conserver checkpoint. Si une ressource nouvelle est réutilisable, enregistrer un candidat au catalogue ; si modification, tracer le diff et l’impact.

## Références à charger selon la tâche
- [production](../../../contracts/production.md)
- [quality](../../../contracts/quality.md)

Compétences connexes : [scene-patching](../scene-patching/SKILL.md), [asset-versioning](../asset-versioning/SKILL.md), [dependency-analysis](../dependency-analysis/SKILL.md).


## Adaptation web V2
Pour le runtime principal, transposer les étapes moteur vers Three.js/Rapier et manifests glTF ; Godot uniquement pour export natif. Lire [architecture V2](../../../docs/02-architecture.md) et [protocole de scène](../../../docs/06-data-and-api.md). Respecter identifiants stables, patch atomique et work/stable heads ; ne pas imposer de build Godot pour valider un monde web.
