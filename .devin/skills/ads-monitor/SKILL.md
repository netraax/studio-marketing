---
name: ads-monitor
description: Surveiller diffusion, dépense, conversions et qualité des données sans mutation.
triggers:
  - user
  - model
---

# ads-monitor

Méthode exécutable dans Marketing Studio. Le compte Google Ads actuel est en lecture seule : aucune création, activation, modification de budget ou dépense réelle sans autorisation explicite du propriétaire.

1. Comparer au moins deux instantanés compatibles persistés dans `ads_performance_daily`; vérifier fraîcheur, timezone, devise et fenêtre.
2. Séparer latence Google, apprentissage, saisonnalité, changements planifiés et vraie anomalie.
3. Ne pas alerter sur pourcentages avec dénominateurs triviaux ni sur fenêtres incomparables.
4. Créer une recommandation ou une entrée de plan quotidien si une investigation est nécessaire; ne pas muter le compte.

## Boucle obligatoire

ANALYSER → AGIR (brouillon ou recommandation) → MESURER → CORRIGER, avec preuves datées et validation humaine avant toute action externe.
