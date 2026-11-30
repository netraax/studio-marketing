# État du projet — Marketing Studio

Dernière mise à jour : 2026-11-30 (fin de session 1)

## Phase actuelle

**PHASE 1 — terminée avec critères validés** → transition vers PHASE 2.

Critère de validation phase 1 : « Les composants indispensables doivent fonctionner réellement
dans Devin, ou leurs limitations doivent être précisément identifiées avec une solution alternative. »
→ SATISFAIT : seo-audit fonctionne réellement (preuves dans reports/) ; la limitation GSC est
identifiée avec solution documentée (fixtures marquées + phase 3 avec credentials).

## Fonctionnalités terminées et réellement testées

| Fonctionnalité | Preuve |
|---|---|
| Starter kit intégré (5 skills, 3 agents, AGENTS.md) | Détection visible dans available_skills en session |
| Skill seo-audit adapté et EXÉCUTÉ dans Devin | `reports/vintalyze/2026-11-30/AUDIT.md` + 7 JSON preuves |
| 15 scripts claude-seo portés | Exécutions réelles : page_checks (4 pages), parse_html, sitemap_discovery, google_auth, content_quality |
| Audit réel vintalyze.fr (4 pages, lecture seule) | Constats documentés avec evidences : sitemap absent, canonicals manquants, schema.org absent |
| Analyse complète de 5 dépôts upstream | docs/UPSTREAM_SOURCES.md — code inspecté par sous-agents, bugs identifiés avec lignes |
| Dépôt Git initialisé | 2 commits propres, .gitignore correct (pas de secrets, pas d'upstream, pas de venv) |

## Fonctionnalités documentées mais non testées en conditions réelles

| Fonctionnalité | Limite |
|---|---|
| gsc_query.py / gsc_inspect.py | Portés — dégradation gracieuse testée, mais aucune donnée GSC réelle (pas de credentials) |
| pagespeed_check.py / crux_history.py | Portés — nécessitent une clé API Google gratuite non configurée |
| content_verify.py / schema_generate.py | Portés — tests unitaires à écrire en phase 2 |

## Fonctionnalités simulées

AUCUNE. Aucune donnée simulée n'a été produite ni présentée comme réelle.

## Fonctionnalités non vérifiées

- Sous-agents personnalisés `.devin/agents/` (researcher/reviewer/test-runner) : échec de démarrage
  en session (copiés après le début de session). À retester dans une nouvelle session.
  Workaround confirmé : subagent_explore intégré (utilisé avec succès pour 4 analyses).
- MCP : aucun serveur configuré (volontaire).
- Devin CLI headless / ACP : non vérifié (session interactive Desktop).

## Problèmes connus

1. **B1 — Credentials Google absents** : bloque la phase 3 (données GSC réelles).
   Action utilisateur requise : OAuth (`google_auth.py --auth`) ou service account.
   Voir docs/BLOCKERS.md pour la procédure.
2. **B2 — Sous-agents personnalisés non confirmés** : voir ci-dessus.
3. Duplication skills starter kit : présents dans `DEVIN-STARTER-KIT/.devin/` (source) et
   `.devin/` (copie active). Sans impact fonctionnel (contenu identique) — le dossier
   DEVIN-STARTER-KIT peut être supprimé par l'utilisateur s'il le souhaite.
4. Encodage console Windows cp1252 : les accents s'affichent mal dans certains affichages
   console (les fichiers JSON/MD sont corrects en UTF-8). Utiliser PYTHONIOENCODING=utf-8.

## Travaux restants (par phase)

- **Phase 2** : moteur engine/, contrats JSON, connecteur GSC avec fixtures, skills restants
  du SEO Pack, skill maître seo-cycle, tests de chaînage
- **Phase 3** : BLOQUÉE par B1 — nécessite credentials Google
- **Phase 4** : persistance SQLite complète, migrations, reprise inter-sessions
- **Phase 5** : dashboard (INTERDITE avant validation phases précédentes)
- **Phase 6** : stabilisation, tests end-to-end, documentation finale

## Prochaine étape prioritaire

**Phase 2** : construire `engine/` (db, contrats, missions) + connecteur GSC testé avec fixtures
marquées + skill seo-cycle orchestrant le cycle complet en mode dégradé.
