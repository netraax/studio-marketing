---
name: ads-attribution
description: Auditer attribution et réconciliation abonnements/revenus sans confondre les sources.
triggers:
  - user
  - model
---

# ads-attribution

Méthode exécutable dans Marketing Studio. Le compte Google Ads actuel est en lecture seule : aucune création, activation, modification de budget ou dépense réelle sans autorisation explicite du propriétaire.

1. Déclarer conversion business, valeur, fenêtre, timezone, devise et décision supportée.
2. Inventorier sources navigateur/serveur/paiement/GA4/Google Ads, leurs règles de comptage, consentement et déduplication.
3. Utiliser `GET /api/projects/<projet>/ads/profitability` et `POST /api/projects/<projet>/ads/conversion-facts` pour distinguer clics, inscriptions gratuites, abonnements payants, revenus et remboursements.
4. Ne pas additionner des rapports incompatibles ni considérer Google Ads comme vérité terrain.
5. Toute configuration de suivi production est documentée mais jamais appliquée sans validation explicite.

## Boucle obligatoire

ANALYSER → AGIR (brouillon ou recommandation) → MESURER → CORRIGER, avec preuves datées et validation humaine avant toute action externe.
