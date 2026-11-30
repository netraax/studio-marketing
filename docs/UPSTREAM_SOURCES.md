# Sources upstream — audit des dépôts

Document d'inventaire des dépôts analysés, conformément à la section 6.7 de la mission.
Date d'analyse : 2026-11-30. Tous les dépôts ont été clonés et leur code source inspecté
(pas seulement les README — rapports d'analyse détaillés produits par sous-agents en session).

## 1. claude-seo — FONDATION RETENUE

- **URL** : https://github.com/AgriciDaniel/claude-seo
- **Commit** : `5d7d85ef32ade08dd4265cb678af8357ca6e6098` (main, 2026-11-26)
- **Version** : 2.6.3 — **Licence** : MIT (Copyright 2026 agricidaniel)
- **Statut** : RÉUTILISÉ — adapté dans `adapters/claude_seo/`

### Fonctionnalités vérifiées (code lu + exécution réelle)

15 scripts Python portés et testés : page_checks (47 contrôles déterministes), parse_html,
fetch_page, sitemap_discovery, content_quality, content_verify, schema_generate, google_auth,
google_properties, gsc_query, gsc_inspect, pagespeed_check, crux_history, url_safety, profile_paths.

### Preuves d'exécution (2026-11-30)

- `page_checks.py --url https://vintalyze.fr` : 47 contrôles exécutés, 5 findings réels
- `sitemap_discovery.py` : preuve que vintalyze.fr n'a aucun sitemap détectable
- `google_auth.py --check` : dégradation propre sans credentials, tier -1
- `gsc_query.py` : échec gracieux sans credentials
- Audit multi-pages réel (4 pages) dans `reports/vintalyze/2026-11-30/`

### Forces constatées dans le code

- Scope GSC lecture seule par défaut (`webmasters.readonly`) — conforme à la mission
- OAuth PKCE + service account, credentials hors projet (`~/.config/claude-seo/`)
- Gestion du problème des requêtes anonymisées GSC (requête sans dimension pour totaux réels)
- Pagination bornée, validation des dimensions, protection SSRF (url_safety)
- Documentation des anomalies de données GSC connues (2025-05-13 → 2026-04-27)

### Adaptations nécessaires (effectuées)

- Invocation directe `python script.py` au lieu du launcher `"${CLAUDE_PLUGIN_ROOT}/scripts/claude-seo"`
- Skills : frontmatter Claude (`user-invocable`) → Devin (`triggers`)
- Agents Claude (`tools: Read, Bash`) → non portés tels quels ; orchestration inline Devin
- Hooks Claude (PostToolUse) : incompatibles, non portés

### Composants écartés

- indexing_notify.py / indexnow_submit.py : APIs d'ÉCRITURE — exclus (règle lecture seule MVP)
- dataforseo_*, keywordseverywhere_api, moz_api : APIs payantes — non autorisées
- shopify_*, matomo_*, bing_* : hors périmètre MVP
- ga4_*, keyword_planner (Google Ads) : phase ultérieure
- drift_* : réservé phase monitoring
- render_page.py/playwright : réservé si SPA rendering nécessaire (vintalyze.fr = Nuxt SSR,
  HTML servi complet — vérifié par word_count 1618 sur HTML brut)

## 2. seomachine — PORTAGE SÉLECTIF (phase 2 éditoriale)

- **URL** : https://github.com/TheCraigHewitt/seomachine
- **Commit** : `120e7b46dc07c98382cd4f68ac5b6515ab9f2604` (main, 2026-10-23)
- **Licence** : MIT (Copyright 2025 Castos)
- **Statut** : ADAPTATION NÉCESSAIRE — composants sélectionnés uniquement, pas avant phase 2

### Analyse

Workspace Claude Code, PAS une application autonome : 24 commandes slash, 11 agents, 26 skills
`.claude/`, scripts Python inégaux. Valeur réelle : méthodologie éditoriale pilotée par données.

### Composants retenus pour portage phase 2

- Pipeline SERP → brief (`research_serp_analysis.py` + `search_intent_analyzer.py`) —
  après correction du bug avéré `fetch_word_count` (méthode inexistante appelée, ligne 113)
- Scoring d'opportunités (`opportunity_scorer.py`) — après correction pondération totalisant 105%
- Planification/rédaction par sections (`article_planner.py`, `section_writer.py`) — dataclasses propres
- Contrôle qualité éditorial (`content_scorer.py`, `engagement_analyzer.py`) — anti-contenu générique
- Templates de contexte de marque (`context/`)

### Composants écartés (avec preuves)

- `wordpress_publisher.py` + plugins PHP + commandes publish : EXCLUS — publication automatique
  interdite par la mission (le code crée des posts draft + catégories + métadonnées Yoast/RankMath)
- `research_priorities_comprehensive.py` : placebo — n'exécute pas réellement les analyses (lignes 57-126)
- `research_trending.py` : cassé (attend `growth_percent`, le module GSC retourne `change_percent`)
- `content_scrubber.py` : cassé (KeyError sur `ai_phrases_replaced`)
- Connecteurs DataForSEO/Exa : APIs payantes non autorisées — les scripts de recherche qui en
  dépendent (competitor_gaps, serp_analysis) ne sont pas utilisables sans budget
- Lisibilité `textstat` : calibrée anglais, inadaptée au français sans recalcul
- Contamination niche Castos/podcast : ~2500 occurrences dans 54 fichiers — nettoyage nécessaire

## 3. open-seo — CONCEPTS UNIQUEMENT, PAS D'INTÉGRATION

- **URL** : https://github.com/every-app/open-seo
- **Commit** : `6f68494e92a695db17f4b22da25e84b9bf1e582c` (tag v0.1.32, 2026-11-23)
- **Licence** : MIT (Copyright 2026 Ben Senescu)
- **Statut** : INCOMPATIBLE pour le MVP — inspiration architecturale seulement

### Justification

Application SaaS complète TypeScript/Cloudflare Workers (React 19, D1, KV, R2, Durable Objects,
Workflows, Better Auth, billing Autumn). Pas une librairie, pas un serveur MCP stdio (HTTP
streamable uniquement). 85-87 outils MCP couplés à toute l'infrastructure SaaS. Docker 4 GiB RAM
minimum. Surdimensionné et structurellement incompatible avec un studio local Python/SQLite.

### Concepts précieux repris (réimplémentation Python prévue phase 2)

- **Scoring d'opportunités GSC+GA4** : pages positions 4-20, score = 50% demande (impressions,
  transformation log1p, percentiles) + 30% valeur business (key events/engagement GA4) +
  20% atteignabilité (20 − position) — exploite des données first-party GRATUITES
- Fusion de 3 lectures SERP anti-poisoning (si SERP externe un jour)
- Garde-fous de coûts : estimation avant action payante, confirmation utilisateur, plafonds
- Séparation stricte données gratuites (GSC/GA4) vs payantes (DataForSEO)

### Coûts

DataForSEO obligatoire pour la valeur centrale (markup 28% en hosted) — non autorisé sans accord.

## 4. mcp-gsc — NON RETENU comme serveur, RECETTES REPRISES

- **URL** : https://github.com/AminForou/mcp-gsc
- **Commit** : `fb2330c16f45c0adf0a8c4981364a4b26f30df41` (main, 2026-11-20)
- **Version** : 0.4.2 — **Licence** : MIT (Copyright 2025 Amin Foroutan)
- **Statut** : NON RETENU en tant que serveur MCP — recettes analytiques reprises

### Comparaison des solutions GSC (exigée section 6.5)

| Critère | mcp-gsc serveur MCP | claude-seo gsc_query.py (porté) | Connecteur direct google-api |
|---|---|---|---|
| Simplicité | Moyenne (serveur MCP à gérer) | Haute (script CLI testé) | Moyenne (à écrire) |
| Fiabilité | Pas de retry/quota mgmt, statut beta | Bonne (pagination, anonymisation gérée) | À construire |
| Sécurité | Token sans chmod, risque supply-chain uvx | Credentials hors projet, PKCE, readonly | Maîtrisée |
| Compatibilité Devin | MCP stdio possible, friction OAuth navigateur | Prouvée (tests réels 2026-11-30) | Native |
| Maintenance | Hors de notre contrôle | Upstream actif + adaptation locale | Nous |
| Réutilisabilité FastAPI | Mauvaise (sorties string LLM, couplage FastMCP) | Bonne (fonctions importables) | Parfaite |
| Auth | OAuth installed-app ou service account | OAuth PKCE ou service account, readonly défaut | Identique |

### DÉCISION : claude-seo gsc_query.py = solution principale (déjà portée et testée)

Compléments repris de mcp-gsc (licence MIT) :
- **Recettes analytiques des 4 skills** : cannibalization-check (dimensions query,page +
  regroupement), content-opportunities (positions 11-20, impressions >100, CTR <3%, score
  impressions × (0.05 − ctr)), indexing-audit, seo-weekly-report — spécifications pour le moteur
- Patterns auth : refresh non destructif du token, instance de service par thread si async
- Manques à compenser dans notre couche : retry/backoff 429/5xx, paramètre aggregationType,
  pagination automatique — prévus dans le connecteur du moteur (phase 2)

## 5. LibreCrawl — NON INTÉGRÉ MVP, réutilisation sélective réservée

- **URL** : https://github.com/PhialsBasement/LibreCrawl
- **Commit** : `789c2364b46d4986efa55c597fca76798521b7ad` (tag v2.51, 2026-11-10)
- **Licence** : MIT (Copyright 2025 Phiality)
- **Statut** : RÉSERVÉ À UNE PHASE FUTURE — besoin non démontré au stade MVP

### Analyse

Le moteur `WebCrawler` EST importable hors Flask (prouvé par `tests/fixture_tests.py`) et riche
métier : extraction SEO complète, canonicals HTTP, X-Robots-Tag, indexabilité, graphe de liens,
Link Score type PageRank, détection de quasi-duplicats, audit sitemap, rendu JS Playwright optionnel.

Mais : orienté application web interactive (résultats en RAM, event log UI, exports couplés à
Flask dans `main.py`, pas de CLI, pas de package). Lacunes SEO vérifiées : pas de `<base href>`,
pas de `rel`/nofollow lien-par-lien, normalisation d'URL rudimentaire, scope sous-domaines rigide,
liens des pages redirigées mal attribués au graphe. Dépendances épinglées anciennes
(requests 2.31.0 — CVE-2024-35195).

### Décision

La mission impose : « Ne l'intègre que si les capacités de crawl de Claude SEO sont insuffisantes. »
**Insuffisance NON démontrée au stade MVP** : vintalyze.fr est un petit site Nuxt SSR (~7 pages
publiques), l'échantillonnage page par page de claude-seo (prouvé le 2026-11-30) suffit.
Si le besoin de crawl massif émerge (détection liens cassés site-wide, graphe de maillage complet) :
1. Option A : réutilisation sélective de `seo_extractor.py`, `issue_detector.py`,
   `crawl_analysis.py`, `sitemap_parser.py` avec wrapper maison
2. Option B : évaluer `advertools` (Scrapy, JSONL streaming, conçu comme bibliothèque)

## 6. Dépôts complémentaires — NON ANALYSÉS à ce stade (réservés, section 6.6)

| Dépôt | Statut | Raison |
|---|---|---|
| avansaber/seo-monster | Non vérifié | À étudier seulement si lacune GSC démontrée — lacune non démontrée |
| crawlseo/crawlseo | Non vérifié | Réservé phase 5 (dashboard) |
| coreyhaines31/marketingskills | Non vérifié | Réservé — ne récupérer que skills SEO non redondants |
| GoogleChrome/lighthouse-ci | Non vérifié | Option tests techniques — phase ultérieure |
| towfiqi/serpbear | Non vérifié | Suivi positions — non prioritaire (GSC gratuit couvre le besoin MVP) |
| tsingyuai/growth-lab | Non vérifié | Inspiration architecturale uniquement |
