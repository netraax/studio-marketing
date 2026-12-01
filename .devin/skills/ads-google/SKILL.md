---
name: ads-google
description: Auditer les performances Google Ads persistées sans mutation.
triggers:
  - user
  - model
---

# ads-google

Méthode exécutable dans Marketing Studio. Le compte Google Ads actuel est en lecture seule : aucune création, activation, modification de budget ou dépense réelle sans autorisation explicite du propriétaire.

1. Charger les données réelles locales : `GET /api/projects/<projet>/ads/overview?days=30` puis vérifier `sync`, `empty_reason`, lignes et nature des données.
2. Si nécessaire, synchroniser en lecture seule : `POST /api/projects/<projet>/ads/sync`.
3. Produire des observations séparées : diffusion, CTR, CPC, conversions plateforme, valeur, données absentes. Ne jamais inventer de zéro significatif.
4. Utiliser `engine/ads/insights.py` ou `GET /api/projects/<projet>/ads/analysis` pour les contrôles déterministes.
5. Toute proposition de changement devient un brouillon ou une recommandation; aucune mutation directe.

## Boucle obligatoire

ANALYSER → AGIR (brouillon ou recommandation) → MESURER → CORRIGER, avec preuves datées et validation humaine avant toute action externe.
