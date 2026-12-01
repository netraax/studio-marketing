---
name: ads-report
description: Produire un rapport publicitaire honnête à partir des données persistées.
triggers:
  - user
  - model
---

# ads-report

Méthode exécutable dans Marketing Studio. Le compte Google Ads actuel est en lecture seule : aucune création, activation, modification de budget ou dépense réelle sans autorisation explicite du propriétaire.

1. Utiliser uniquement les données locales réelles et les journaux `ads_sync_runs`/`ads_operations`.
2. Citer période, compte, devise, nombre de lignes, lacunes, statut de mesure et incertitudes.
3. Distinguer plateforme Google Ads, événements business et revenus réconciliés.
4. Inclure actions réalisées, actions seulement proposées, validations humaines et prochaine vérification.
5. Ne pas masquer les états vides ou partiels dans un résumé exécutif.

## Boucle obligatoire

ANALYSER → AGIR (brouillon ou recommandation) → MESURER → CORRIGER, avec preuves datées et validation humaine avant toute action externe.
