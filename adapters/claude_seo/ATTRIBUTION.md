# Attribution — claude-seo

Les scripts de `scripts/` et les documents de `references/` sont extraits du projet
**claude-seo** de Daniel Agrici, sous licence MIT (voir `LICENSE-upstream.txt`).

- Source : https://github.com/AgriciDaniel/claude-seo
- Commit exact : `5d7d85ef32ade08dd4265cb678af8357ca6e6098` (branche `main`, 2026-11-26)
- Version upstream : 2.6.3
- Licence : MIT — Copyright (c) 2026 agricidaniel

## Scripts repris (15)

| Script | Rôle | Dépendances externes |
|---|---|---|
| url_safety.py | Protection SSRF, fetch borné | requests |
| profile_paths.py | Répertoire de credentials isolé | stdlib |
| fetch_page.py | Récupération HTTP de pages | requests |
| parse_html.py | Extraction HTML structurée | requests, bs4 |
| page_checks.py | 47 contrôles on-page déterministes | bs4, lxml |
| sitemap_discovery.py | Découverte/validation sitemaps | requests, idna |
| content_quality.py | Analyse qualité contenu | stdlib |
| content_verify.py | Vérification affirmations contenu | stdlib |
| schema_generate.py | Génération Schema.org JSON-LD | stdlib |
| google_auth.py | Gestion credentials Google (OAuth/SA, lecture seule) | google-auth |
| google_properties.py | Résolution propriétés GSC | stdlib |
| gsc_query.py | Search Analytics API (clics, impressions, CTR, positions) | google-api-python-client |
| gsc_inspect.py | URL Inspection API | google-api-python-client |
| pagespeed_check.py | PageSpeed Insights + CrUX | google-auth (clé API) |
| crux_history.py | Historique CrUX 25 semaines | google-auth (clé API) |

## Adaptations par rapport à upstream

1. Invocation directe `python <script>.py` au lieu de `"${CLAUDE_PLUGIN_ROOT}/scripts/claude-seo" run <script>.py`
   (le launcher bash/venv de Claude Code n'est pas repris — les scripts sont du Python standard).
2. Credentials : mécanisme upstream conservé (`~/.config/claude-seo/` ou variable `CLAUDE_SEO_PROFILE_DIR`).
3. Exclus volontairement (hors MVP ou non conformes aux règles) : indexing_notify.py (API d'écriture),
   indexnow_submit.py, shopify_*, matomo_*, bing_*, moz_*, dataforseo_* (payant), ga4_* (phase future),
   keyword_planner.py (Google Ads), keywordseverywhere_api.py (payant), drift_* (phase monitoring), hooks/.

## Portage optionnel Keyword Planner

`scripts/keyword_planner.py` : adaptation sélective du même commit MIT ci-dessus. Seule la génération d'idées est portée. Configuration YAML Ads séparée, aucune mutation Ads, dépendance optionnelle et résultats bornés. Cette intégration ne modifie pas google_auth.py ni GSC.
