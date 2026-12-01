---
name: ads-create
description: Préparer un brouillon Google Search versionné, relu, sans activation.
triggers:
  - user
  - model
---

# ads-create

Méthode exécutable dans Marketing Studio. Le compte Google Ads actuel est en lecture seule : aucune création, activation, modification de budget ou dépense réelle sans autorisation explicite du propriétaire.

1. Réutiliser l'assistant validé du dashboard (Publicité → Assistant) ou le contrat `engine/ads/contracts.py` schema_version=2.
2. Vérifier structure responsive Search : 3-15 titres, 2-4 descriptions, landing HTTPS du projet, mots-clés exact/phrase, budget quotidien sous plafond backend.
3. Enregistrer via `POST /api/projects/<projet>/ads/drafts`; reprendre via `PUT /api/projects/<projet>/ads/drafts/<campaign_id>` avec `expected_version`.
4. Faire relire via `POST .../review` (`reviewed_local`, `revision_requested` ou `rejected`).
5. La création distante reste bloquée par `ads_write_policy`; ne pas contourner. Le cas échéant utiliser `validate_only` avant toute création PAUSED explicitement confirmée.

## Boucle obligatoire

ANALYSER → AGIR (brouillon ou recommandation) → MESURER → CORRIGER, avec preuves datées et validation humaine avant toute action externe.
