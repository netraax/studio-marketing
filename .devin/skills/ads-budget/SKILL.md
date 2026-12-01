---
name: ads-budget
description: Raisonner budget, enchères, pacing et limites publicitaires avec hypothèses explicites.
triggers:
  - user
  - model
---

# ads-budget

Méthode exécutable dans Marketing Studio. Le compte Google Ads actuel est en lecture seule : aucune création, activation, modification de budget ou dépense réelle sans autorisation explicite du propriétaire.

1. Convertir correctement centimes et micros; afficher les unités.
2. Calculer break-even et scénarios bas/incertain/haut dans `engine/ads/estimates.py` ou `engine/ads/economics.py`.
3. Distinguer budget préparé, plafond backend, budget réellement transmis et dépense observée.
4. Ne jamais augmenter, transférer ou autoriser un budget sans validation humaine et autorisation d'écriture.
5. Documenter hypothèses, sensibilité, rollback et seuil de décision.

## Boucle obligatoire

ANALYSER → AGIR (brouillon ou recommandation) → MESURER → CORRIGER, avec preuves datées et validation humaine avant toute action externe.
