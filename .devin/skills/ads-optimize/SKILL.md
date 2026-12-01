---
name: ads-optimize
description: Diagnostiquer et préparer des optimisations soumises à validation, sans application directe.
triggers:
  - user
  - model
---

# ads-optimize

Méthode exécutable dans Marketing Studio. Le compte Google Ads actuel est en lecture seule : aucune création, activation, modification de budget ou dépense réelle sans autorisation explicite du propriétaire.

1. Charger performance, rentabilité, hypothèses et derniers journaux avant toute proposition.
2. Comparer ne rien changer, expérimenter, ou préparer une mutation; évaluer preuve causale et coût d'opportunité.
3. Classer recommandations avec confiance, mesure de succès, risque, rollback et validation requise.
4. Toute mutation future passe par brouillon versionné, relecture humaine, politique d'écriture, validate_only puis état PAUSED.
5. Ne jamais utiliser un benchmark ou seuil fixe comme autorisation suffisante.

## Boucle obligatoire

ANALYSER → AGIR (brouillon ou recommandation) → MESURER → CORRIGER, avec preuves datées et validation humaine avant toute action externe.
