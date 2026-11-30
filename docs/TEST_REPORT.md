# Rapport de tests — Phase 6 (2026-12-01)

## Tests unitaires — 13/13 PASS (0.09s)

- Invariant contrat : erreur ≠ completed (rejet validé), mark_error propage le statut
- data_nature invalide rejetée à la construction
- Migrations idempotentes, anti-doublons gsc_stats, isolation fixture/reel et multi-projets
- Scoring : CTR référence décroissante, zones d'opportunité, tri, marquage fixture/confiance

## Tests d'intégration API — 8/8 PASS (0.20s)

- health : données réelles + fixtures exclues vérifiées
- overview : conforme aux totaux officiels GSC (114 clics/1061 imp sur 28j — vérité terrain)
- keywords : position pondérée, vinted crm cohérent (0 clic, 60+ imp)
- **aucune fixture servie dans les vues business** (4 endpoints vérifiés)
- striking-distance réel : vinted crm détecté
- validation roundtrip approved→pending en base
- mode bypass refusé (HTTP 400)
- 10 types de missions exposés

## Tests end-to-end — mission réelle ACP (preuve la plus forte)

Run `9942d480d01a` (refresh_gsc, 2026-12-01) : dashboard → ACP → skill seo-gsc invoqué →
moteur Python → GSC réel → SQLite. completed/end_turn, 24 889 tokens réels,
3 permissions forwardées et approuvées. Anti-doublons vérifié en conditions réelles
(52 doublons écartés, analysé honnêtement par l'agent).

## Contrôles sécurité — conformes

Détaillés dans SECURITY.md : 0 secret versionné, CORS restreint, SQL paramétré,
pas de shell arbitraire, bypass interdit.

## Non testé — honnêteté

- session/cancel ACP implémenté mais non exercé en mission réelle
- session/load (reprise) implémenté mais non testé
- Frontend : vérifié manuellement en navigateur (7+1 écrans), pas de tests automatisés UI
- Pas de test de charge (usage local mono-utilisateur)
