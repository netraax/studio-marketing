---
name: seo-audit
description: Audit SEO d'une page ou d'un site (contrôles déterministes + analyse). Pour une page unique ou un premier audit technique sans dashboard.
argument-hint: "<url> [--site]"
triggers:
  - user
  - model
---

# Audit SEO — page ou site (adapté de claude-seo, MIT, voir adapters/claude_seo/ATTRIBUTION.md)

## Invocation canonique des scripts dans ce projet

Les scripts Python s'exécutent depuis la racine du projet, avec le venv local :

```
.venv/Scripts/python.exe adapters/claude_seo/scripts/<script>.py [args]
```

(Windows : utiliser `.venv/Scripts/python.exe`. Ne jamais invoquer avec un Python système
non vérifié — les dépendances sont installées dans `.venv`.)

## Processus pour UNE PAGE

1. **Contrôles déterministes d'abord** — ne jamais recompter à la main ce que le script mesure :

```
.venv/Scripts/python.exe adapters/claude_seo/scripts/page_checks.py --url <url>
```

Le JSON contient `facts`, `findings` (id stable, severity, message, evidence),
`not_checked`, `thresholds`, `summary`. 47 contrôles mécaniques : titre, meta description,
H1-H6, canonical, robots, images, liens, URL, taille HTML, Open Graph, JSON-LD, contenu.

2. **Extraction structurée** si une analyse plus fine du contenu est nécessaire :

```
.venv/Scripts/python.exe adapters/claude_seo/scripts/parse_html.py --url <url> --json
```

3. **Jugement** — ton travail est l'interprétation, pas le re-comptage :
   - Décide si chaque finding est pertinent pour CETTE page (un `noindex` sur une page
     de remerciement est voulu ; `thin-content` sur une page contact est acceptable).
   - Les seuils de longueur sont des heuristiques d'affichage Google, pas des règles
     officielles : dire « peut être tronqué dans les résultats », jamais « trop long pour Google ».
   - `not_checked` = non vérifié, jamais « passed ».
   - Compare `word_count` aux minimums par type de page dans
     `adapters/claude_seo/references/quality-gates.md`.

4. **Éléments techniques complémentaires** à vérifier dans le JSON ou le HTML :
   canonical, meta robots, Open Graph, Twitter Card, hreflang si multilingue,
   données structurées (types détectés vs opportunités — voir
   `adapters/claude_seo/references/schema-types.md` ; ne jamais recommander HowTo ni FAQ
   pour les rich results).

## Processus pour un SITE (--site)

1. Lancer d'abord l'analyse de la page d'accueil comme ci-dessus.
2. Découverte sitemap et robots.txt :

```
.venv/Scripts/python.exe adapters/claude_seo/scripts/sitemap_discovery.py <url> --json
```

3. À partir du sitemap (ou des liens internes de la page d'accueil si absent),
   auditer un échantillon représentatif de pages (5-15 max en MVP) avec page_checks.py.
   Respecter un délai d'au moins 1 seconde entre requêtes.
4. Agréger : problèmes systémiques (présents sur plusieurs pages) vs problèmes isolés.

## Règles de sortie Marketing Studio

- Sauvegarder les artefacts sous `reports/<client>/<date-iso>/` : JSON brut des scripts
  (preuve) + `AUDIT.md` synthétique.
- `AUDIT.md` structure : score par catégorie, constats priorisés (Critical > High > Medium > Low)
  avec evidence citée, plan d'action, sections « vérifié » vs « non vérifié ».
- Distinguer explicitement : donnée réelle mesurée / heuristique / non vérifiable.
- Ne jamais inventer un finding absent du JSON ou du HTML. Citer la preuve pour chaque constat.
- Si un script échoue : rapporter l'erreur exacte, ne pas contourner, proposer la correction.

## Restrictions

- Lecture seule : aucune modification du site audité, aucune soumission à des APIs d'indexation.
- Pas de crawl massif sans autorisation (max 15 pages en MVP, respect robots.txt).
- Aucune donnée simulée présentée comme réelle.
