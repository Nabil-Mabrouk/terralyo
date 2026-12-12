# Personnalisation de la palette et des polices

La galerie écrit les choix confirmés dans `frontend/src/design/project.json`,
sous `appearance`. L'aperçu et la page générée utilisent le même rendu.
Le manifeste est protégé contre l'écrasement par Copier.

```json
{
  "colors": { "accent": "#176447" },
  "heading_font": "serif",
  "body_font": "humanist"
}
```

Les clés de couleurs autorisées pour chaque style sont déclarées dans
`frontend/src/design/catalog.json`, sous `customization.colors`. Les valeurs
sont des codes HEX à six chiffres. Une clé absente garde la valeur du style.
Les polices proposées sont `default` (police d'origine), `sans` (Arial), `serif`
(Georgia), `humanist` (Trebuchet MS) et `mono` (Courier New), avec des replis
système déclarés dans `frontend/src/design/appearance.ts`. Aucun fichier de
police supplémentaire n'est téléchargé ; les styles d'origine peuvent déjà
charger leurs propres polices. Le rendu peut varier selon le système.

Les tokens sont appliqués en ligne sur la racine de la landing : ils priment
sur les valeurs CSS ordinaires. Pour reprendre un token dans `project.css`,
supprimer sa valeur dans `appearance.colors` ; pour rétablir les polices
d'origine, utiliser `default`. Ne pas ajouter de `!important` pour contourner
le manifeste. Les personnalisations concernent la landing, pas le dashboard.

Orbital reprend l'accent dans son étage central 3D ; Prisme reprend l'accent
et la lumière secondaire dans son ruban. Le réglage s'applique sans recréer
le renderer. Les autres matériaux et surfaces décoratives restent ceux du style.

Le repère de contraste de la galerie compare seulement le texte principal et
le fond. Vérifier également liens, boutons, texte secondaire et sections inversées
avant de livrer une palette. Tester les polices avec le contenu réel sur mobile :
un changement de famille peut modifier les retours à la ligne et la hauteur.

Fermer l'aperçu annule les modifications non confirmées. Réinitialiser revient
aux valeurs du style dans l'aperçu ; il faut confirmer ce choix pour l'enregistrer.
