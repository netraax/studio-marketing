---
name: ads-math
description: Calculer CPC, CPA, ROAS, break-even et rentabilité sans inventer les entrées.
triggers:
  - user
  - model
---

# ads-math

Méthode exécutable dans Marketing Studio. Le compte Google Ads actuel est en lecture seule : aucune création, activation, modification de budget ou dépense réelle sans autorisation explicite du propriétaire.

1. Identifier décision, devise, période, unités, taxes/remboursements, marge et base d'attribution.
2. Utiliser les fonctions déterministes `engine/ads/economics.py`; vérifier divisions par zéro et fenêtres incompatibles.
3. Distinguer conversions Google Ads, inscriptions gratuites, abonnements payants et revenu réconcilié.
4. Produire formules, entrées, bornes, inconnues et implications; jamais de prévision ponctuelle présentée comme promesse.

## Boucle obligatoire

ANALYSER → AGIR (brouillon ou recommandation) → MESURER → CORRIGER, avec preuves datées et validation humaine avant toute action externe.
