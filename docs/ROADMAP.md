# Feuille de route — Marketing Studio

## PHASE 1 — Audit et portage ✅ TERMINÉE (2026-11-30)

Livrables produits : matrice compatibilité, rapport audit (reports/), inventaire composants,
architecture, premiers composants adaptés (seo-audit + 15 scripts), blocages documentés.

## PHASE 2 — Assemblage du moteur SEO (EN COURS)

- [ ] engine/db.py — SQLite + migrations + entités
- [ ] engine/contracts.py — enveloppes mission JSON + validation
- [ ] engine/gsc.py — connecteur GSC (retry, pagination, aggregationType) + mode fixture
- [ ] engine/opportunities.py — scoring documenté
- [ ] engine/missions.py — orchestration états/étapes/reprise
- [ ] Skills SEO Pack : seo-gsc, seo-content, seo-opportunities, seo-article, seo-report
- [ ] Skill maître seo-cycle
- [ ] Tests : chaînage complet en mode fixture
- Critère : cycle de test complet sans dashboard, erreurs propagées

## PHASE 3 — Test bout en bout Vintalyze (BLOQUÉE par B1)

- Credentials Google requis (voir docs/BLOCKERS.md)
- Comparaison avec l'interface officielle GSC
- Aucune publication automatique

## PHASE 4 — Persistance et suivi

- Migrations stabilisées, reprise inter-sessions testée, exports

## PHASE 5 — Dashboard (INTERDITE avant validation phases précédentes)

- Examiner crawlseo avant développement
- Backend FastAPI local + React

## PHASE 6 — Stabilisation finale

- Tests end-to-end, sécurité, documentation
