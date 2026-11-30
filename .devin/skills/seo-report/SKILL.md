---
name: seo-report
description: Produire le rapport structuré d'une mission SEO (preuves, statuts honnêtes, prochaine action).
argument-hint: "<project_id> [mission_id]"
triggers:
  - user
  - model
---

# Rapport de mission SEO

1. Charger la mission et ses étapes :
   - `PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe engine/missions.py status <project_id>`
   - enveloppes : `reports/<project_id>/<date>/step_*.json` et table `mission_steps`
2. Produire `reports/<project_id>/<date>/MISSION-<id>.md` :

## Structure obligatoire

- **Mission** : id, projet, date, statut global (completed/partial/error — honnête)
- **Nature des données** : tableau réel/fixture/absent/erreur PAR étape
- **Statistiques GSC** : totaux site (pas somme de requêtes), période, tendances
  uniquement si données réelles suffisantes
- **Audit** : constats avec preuves (finding ids, evidences citées), vérifié vs non vérifié
- **Opportunités** : fiches complètes (requête, page, intention, action, impact, effort,
  confiance, risques, métrique à surveiller) — triées par score avec méthodologie rappelée
- **Actions proposées** : distinguer proposé / validé / publié — rien de publié sans validation
- **Blocages/erreurs** : erreurs exactes, jamais masquées
- **Prochaine action** : explicite et vérifiable
- **Coûts** : APIs payantes (normalement 0) separés des couts execution Devin

3. Interdictions : aucune invention de résultat, aucune statistique non sourcée,
   aucune attribution causale hâtive (corrélation ≠ causation SEO),
   aucune promesse de classement ou de délai.
