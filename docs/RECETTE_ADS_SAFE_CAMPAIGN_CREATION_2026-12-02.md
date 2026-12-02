# Recette — branche `fix/ads-safe-campaign-creation` — 2026-12-02

## Identifiants

| Élément | Valeur |
|---|---|
| Branche source | `origin/fix/ads-safe-campaign-creation` (PR #4) |
| SHA testé (base) | `b712e38` |
| SHA correctifs recette | `b07d3e0c33762f5b63ea1bcd743fcbb2753e670c` (branche locale `recette/ads-safe-campaign-creation`, ahead 1, non poussée) |
| Worktree de test | `C:\Users\Dils\Desktop\studio-marketing-safe-ads` (isolé de la copie personnelle `stadio marketing`) |
| Sauvegarde base SQLite | `storage/backups/recette-ads-safe-20261202-133146/marketing-studio.db` — integrity_check ok avant toute copie |
| Environnement | Windows, Python 3.12.6, pytest 9.2.0, google-ads 35.1.0 (API v23), Node 26.x, npm 10.x |
| Backend de test | uvicorn isolé sur port **8767**, copie de la vraie base dans le worktree (le port 8765 du Studio propriétaire n'a pas été touché) |

Le chantier « sécurité Windows / ACL / autostart » abandonné n'a **pas** été repris : aucune clé de registre, aucun compte, aucune ACL modifiés.

## Résultats des commandes

| Étape | Commande | Résultat |
|---|---|---|
| Compilation | `python -m compileall` | PASS |
| Suite unitaire complète | `pytest tests/unit` (puis `pytest -q` final) | **PASS — 233 passed**, 2 warnings DeprecationWarning FastAPI `on_event` (pré-existants) |
| Tests ciblés Ads initiaux | 26 tests | PASS |
| Intégration API | `pytest tests/test_integration_api.py` avec `MARKETING_STUDIO_TEST_BASE=http://127.0.0.1:8767` | **PASS — 8 passed** |
| Build frontend | `npm run build` | PASS (warning chunk > 500 kB pré-existant) |
| Lint frontend | `npx oxlint src` | PASS — 0 erreur, warnings pré-existants uniquement |
| Tests frontend node | `node --test tests/*.test.mjs` | **PASS — 11/11** (adsDesign, adsPreview) |
| Introspection SDK google-ads v23 | enums `CampaignStatus.PAUSED` internes, champs `start_date_time`/`end_date_time`, mutate | PASS — vérifié sur le vrai SDK 35.1.0 |

## Matrice de recette A–F

| Zone | Statut | Détail |
|---|---|---|
| **A — Création/exploitation campagnes Ads** | **PASS hors réseau** / réel BLOQUÉ | Création atomique validate_only vérifiée avec le vrai SDK v23 (opérations budget+campagne+adgroup+ad groupées, statut PAUSED via enum interne, dates, micros) ; changement de statut enable/pause testé (digest + version, rejet mauvais digest, 403 sans owner token) ; create/status renvoient 403 fail-closed sans owner token. **Validation sur compte de test Google réel : BLOQUÉ** — aucun customer_id de compte de test non facturable n'est configuré ; non simulé, à faire par le propriétaire. |
| **B — Copilote / assistant** | PASS partiel | Tests unitaires et navigation UI OK ; scénarios copilote profonds non rejoués manuellement. |
| **C — Devin (types de mission, interruption)** | PASS partiel | Type `decouverte_mots_cles` (11e type) présent et test d'intégration mis à jour en conséquence ; test d'interruption ACP réel NON TESTÉ (CLI devin non disponible dans le shell de recette). |
| **D — GSC / guide SEO** | PASS hors réseau | Tests unitaires et intégration sur copie de la vraie base ; refresh GSC réel NON TESTÉ (lecture seule, hors scope réseau). |
| **E — Isolation multisite / Git / production** | PASS partiel | Switch Vintalyze ↔ Pianity vérifié en navigateur (plans du jour distincts) ; rejet cross-projet confirmé (404 pour ids de missions étrangers sur les endpoints de report) ; ciblage Git/PR par projet couvert par les tests unitaires. Push/PR/production réels NON TESTÉS par construction. |
| **F — Ads / Keyword Planner multisite** | **PASS hors réseau** | Contrat « compte explicite » vérifié : Keyword Planner bloque **avant** de construire la requête Google quand customer_id absent (fail-closed) ; endpoints ads renvoient 409 « Compte Google Ads non configure explicitement » pour les deux projets sans association explicite ; aucun fallback implicite. Association réelle des comptes : NON FAIT — exige vérification humaine des IDs. |

## Anomalies trouvées et corrigées dans `b07d3e0`

1. **Keyword Planner** (`adapters/claude_seo/scripts/keyword_planner.py`) : la requête Google était construite **avant** le contrôle du customer_id explicite. Contrôle déplacé en amont — fail-closed réel, aucun objet requête créé sans compte.
2. **`create_search_campaign` sur projet Ads désactivé** : `read_draft` levait `AdsAccessDenied` non interceptée → **500** au lieu d'un refus propre (anomalie initialement observée sur Pianity). Désormais `creation_precheck` retourne `{"ok": false, "stage": "policy"}` et le création renvoie un statut `blocked` (test `test_disabled_project_creation_returns_blocked_not_exception` ajouté).
3. **Frontend** (`api.js`, `PlanTravail.jsx`, `Settings.jsx`) : URLs en dur `http://127.0.0.1:8765` remplacées par le helper partagé — le dashboard servi par n'importe quel backend (dont le 8767 de recette) appelle désormais son propre hôte en production ; ajout du helper `del()`. C'était la cause du tableau de bord initialement vide en recette isolée.
4. **Tests d'intégration** : port paramétrable via `MARKETING_STUDIO_TEST_BASE` (défaut 8765 inchangé) — permet la recette sur backend isolé sans toucher au Studio du propriétaire ; assertion 10 → 11 types de mission (`decouverte_mots_cles` est un ajout légitime de la branche).
5. **`tests/unit/test_keyword_discovery.py`** : test de succès mocké mis à jour pour fournir un customer_id explicite, conforme au nouveau contrat.
6. **Nouveaux tests** : `tests/unit/test_ads_campaign_status.py` (6 tests — enable/pause, rejet digest/version, 403 owner) et extension de `tests/unit/test_ads_atomic_creation.py` (vérification des vrais types SDK v23 : nombre d'opérations, PAUSED via enum interne, dates, micros budget).

## Anomalies non corrigées / limites

- **Warnings oxlint pré-existants** (variables inutilisées etc.) — hors périmètre minimal, non traités.
- **Warning chunk > 500 kB** au build Vite — pré-existant.
- Le test SEO `seo_actions` exige la vraie base (tables `recommendations`) : il passe sur copie de la vraie base mais échouerait sur base vierge — comportement hérité, documenté, non modifié.

## Non testé (honest status)

- Validation Google Ads réelle sur compte de test non facturable (BLOQUÉ : pas de customer_id de test configuré).
- Keyword Planner réel (API payante/facturable — interdit sans autorisation).
- GSC réel, interruption Devin ACP réelle, push/merge/déploiement.
- Aucune dépense réelle, aucune mutation réseau vers Google, aucun push.

## Verdict

Recette hors réseau **PASS** sur `b07d3e0`. La branche ne doit pas être fusionnée telle quelle sans : (1) revue du commit de correctifs par le propriétaire, (2) validation sur compte Google Ads de test, (3) décision humaine explicite.
