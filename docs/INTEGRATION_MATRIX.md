# Matrice de compatibilité — Phase 1 (2026-11-30)

Légende statuts : ✅ validé par exécution réelle | ⚠️ adaptation nécessaire | ❌ incompatible/écarté | ⏳ réservé phase future | 🔶 concept repris sans code

## A. Composants claude-seo (fondation)

| Composant | Statut | Preuve / justification |
|---|---|---|
| page_checks.py | ✅ Réutilisé directement | 47 contrôles exécutés sur vintalyze.fr le 2026-11-30, 4 pages, JSON produits |
| parse_html.py | ✅ Réutilisé directement | Extraction structurée réelle (11 liens internes, 0 schema) |
| fetch_page.py | ✅ Réutilisé directement | Fetch réel avec protection SSRF |
| sitemap_discovery.py | ✅ Réutilisé directement | Preuve absence sitemap vintalyze.fr (404 × 7+ chemins) |
| google_auth.py | ✅ Réutilisé directement | `--check` et `--check --json` exécutés — tier -1 propre sans creds |
| google_properties.py | ✅ Réutilisé directement | Importé par gsc_query sans erreur |
| gsc_query.py | ⚠️ Porté, testé dégradation — réel GSC non testé (pas de credentials) | Échec gracieux sans creds ; test réel en phase 3 |
| gsc_inspect.py | ⚠️ Porté, non testé (nécessite credentials) | Phase 3 |
| pagespeed_check.py | ⚠️ Porté, non testé (nécessite clé API gratuite) | À tester quand clé API configurée |
| crux_history.py | ⚠️ Porté, non testé (nécessite clé API gratuite) | Idem |
| content_quality.py | ✅ CLI validé (`--help`, lecture stdin) | Test fonctionnel |
| content_verify.py | ⚠️ Porté, test unitaire à écrire | Phase 2 |
| schema_generate.py | ⚠️ Porté, test unitaire à écrire | Phase 2 |
| url_safety.py / profile_paths.py | ✅ Réutilisés (dépendances internes) | Chargés par les scripts ci-dessus |
| Skills claude-seo (markdown) | ⚠️ Adaptation nécessaire | Pattern validé avec seo-audit adapté ; format `${CLAUDE_PLUGIN_ROOT}` → chemins projet ; `user-invocable` → `triggers` |
| Agents claude-seo (20 fichiers) | ❌ Format incompatible | `tools: Read,Bash`/`maxTurns` = Claude Code ; orchestration remplacée par skills Devin inline |
| hooks/hooks.json | ❌ Incompatible | PostToolUse/matcher = spécifique Claude Code |
| indexing_notify.py / indexnow_submit.py | ❌ Écarté volontairement | APIs d'écriture — violation règle lecture seule MVP |
| dataforseo_*, moz_api, keywordseverywhere | ❌ Écarté | APIs payantes non autorisées |
| shopify_*, matomo_*, bing_*, ga4_*, drift_* | ⏳ Phase future | Hors périmètre MVP |
| render_page.py + playwright | ⏳ Réservé | Non nécessaire : vintalyze.fr = Nuxt SSR (preuve : word_count 1618 sur HTML brut) |

## B. Composants seomachine

| Composant | Statut | Justification |
|---|---|---|
| article_planner.py / section_writer.py | ⏳ Phase 2 — adaptation | Dataclasses propres, méthodologie forte |
| content_scorer.py / engagement_analyzer.py | ⏳ Phase 2 — adaptation | Quality gate éditorial, nécessite calibrage français |
| opportunity_scorer.py | ⚠️ Concept repris, code à corriger | Pondération 105% (bug vérifié) |
| research_serp_analysis.py | ⚠️ Cassé + dépendance DataForSEO payante | Bug fetch_word_count vérifié ; DataForSEO non autorisé |
| research_quick_wins.py | ⚠️ Concept repris (quick wins positions 11-20) | Dépend GSC (ok) mais bug conversion float + DataForSEO pour enrichissement |
| wordpress_publisher.py + plugins PHP | ❌ EXCLUS | Publication automatique interdite |
| research_priorities_comprehensive.py | ❌ Écarté | Placebo — n'exécute pas les analyses (vérifié lignes 57-126) |
| research_trending.py / content_scrubber.py | ❌ Cassés | KeyError/clés incompatibles vérifiés |
| skills marketing `.claude/` (26) | ⏳ Revue sélective phase 2 | Format proche mais références Claude à adapter |
| Lisibilité textstat | ❌ Inadapté français | Calibré anglais (Flesch etc.) |

## C. Autres dépôts

| Dépôt | Verdict | Justification |
|---|---|---|
| open-seo | ❌ Non intégré — 🔶 concepts repris | SaaS TypeScript/Cloudflare complet, incompatible Python/SQLite local ; concepts : scoring opportunités 50/30/20, garde-fous coûts |
| mcp-gsc serveur MCP | ❌ Non retenu | Voir comparaison dans UPSTREAM_SOURCES.md §4 — claude-seo gsc_query.py retenu |
| mcp-gsc skills (recettes) | 🔶 Repris comme spécifications | cannibalization-check, content-opportunities, indexing-audit, weekly-report |
| LibreCrawl | ⏳ Réservé — non intégré MVP | Insuffisance claude-seo non démontrée (petit site) ; réutilisation sélective possible plus tard |
| seo-monster / crawlseo / marketingskills / lighthouse-ci / serpbear / growth-lab | ⏳ Non analysés — réservés | Conforme section 6.6 : pas d'installation systématique |

## D. Environnement Devin — vérifications réelles (2026-11-30)

| Capacité | Statut | Preuve |
|---|---|---|
| Skills `.devin/skills/<nom>/SKILL.md` projet | ✅ FONCTIONNEL | 5 skills starter kit + seo-audit détectés dynamiquement (visible dans available_skills en session) |
| Découverte dynamique de nouveaux skills | ✅ FONCTIONNEL | seo-audit créé en session → détecté immédiatement sans redémarrage |
| Format frontmatter Devin (`triggers`, `argument-hint`) | ✅ FONCTIONNEL | Documentation officielle + skill seo-audit chargé correctement |
| Sous-agents intégrés (subagent_explore) | ✅ FONCTIONNEL | 4 analyses de dépôts exécutées en arrière-plan avec rapports détaillés |
| Sous-agents personnalisés `.devin/agents/` | ⚠️ NON VÉRIFIÉ POSITIVEMENT | Échec démarrage profil `researcher` en session — copie effectuée après début de session ; à retester dans une nouvelle session. Workaround : subagent_explore |
| MCP `.devin/mcp_config.json` | ✅ Format validé (vide) | Aucun serveur configuré — volontaire (budget nul) |
| AGENTS.md racine projet | ✅ FONCTIONNEL | Chargé automatiquement (règles lazy-loaded visibles en session) |
| Python 3.12.6 Windows + venv | ✅ FONCTIONNEL | venv créé, 12 dépendances installées, scripts exécutés |
| Node v26/npm 10 | ✅ Disponible | Non utilisé en phase 1 |
| Git | ✅ FONCTIONNEL | Dépôt initialisé, commits propres |
| Devin Cloud / CLI headless / ACP | ❓ Non vérifié | Session interactive Desktop uniquement — pas de preuve d'accès CLI headless pour automatisation future |

## E. Bloquant identifié

| # | Blocage | Impact | Contournement |
|---|---|---|---|
| B1 | Pas de credentials Google (GSC/PSI/CrUX) | Impossible de tester les données réelles GSC — phase 3 bloquée | Développement avec fixtures marquées + tests de dégradation ; nécessite action utilisateur (OAuth ou service account) |
| B2 | Sous-agents personnalisés non confirmés | Orchestration seo-cycle à adapter | subagent_explore/général intégrés suffisent ; retester en nouvelle session |

---

## CrawlSEO (ajout phase 5, 2026-12-01)

- **Dépôt** : https://github.com/crawlseo/crawlseo — MIT
- **Verdict** : backend NON réutilisable (Next.js 16 + Prisma + PostgreSQL + Auth.js + job queue
  en SQL Postgres spécifique — incompatible Python/SQLite). Inspiration UX forte + portage sélectif.
- **Porté dans le dashboard** : badges de position (Top 3/10/20), indicateur de fraîcheur
  "données jusqu'au", heuristique striking-distance (positions 4-20, impressions >= 20,
  courbe CTR attendue documentée) implémentée en Python dans le backend FastAPI.
- **Non porté** : les 45 composants React (couplés à Next/Prisma/alias @/tokens Tailwind v4 —
  extraction possible mais coûteuse ; notre UI légère couvre le besoin), MCP server, DataForSEO
  (payant — interdit), auth multi-utilisateurs (inutile en local).
- **Concepts retenus pour plus tard** : content decay (comparaison 28j glissants vs 28j précédents),
  empty states orientés action, états de jobs explicites, health score crawl.
