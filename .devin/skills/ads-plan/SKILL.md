---
name: ads-plan
description: Construire un plan publicitaire Search fondé sur objectifs, économie et preuves.
triggers:
  - user
  - model
---

# ads-plan

Méthode exécutable dans Marketing Studio. Le compte Google Ads actuel est en lecture seule : aucune création, activation, modification de budget ou dépense réelle sans autorisation explicite du propriétaire.

1. Identifier objectif business, conversion réelle, valeur, marge, contraintes cash, géographie, langue et horizon.
2. Joindre Keyword Planner et SEO via `GET /api/projects/<projet>/ads/keywords`; ne jamais assimiler volume payant et impressions SEO.
3. Estimer uniquement avec hypothèses explicites via `POST /api/projects/<projet>/ads/estimate`.
4. Définir architecture Search, ciblage, mesure, garde-fous, critères d'arrêt et prochaine décision réversible.
5. Ne pas utiliser de règle universelle de budget ou benchmark comme autorisation.

## Boucle obligatoire

ANALYSER → AGIR (brouillon ou recommandation) → MESURER → CORRIGER, avec preuves datées et validation humaine avant toute action externe.
