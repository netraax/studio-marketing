# Architecture — Marketing Studio

Version : 1.0 (phase 1) — 2026-11-30

## Principes structurants

1. **Moteur avant interface** : tout fonctionne en CLI/scripts sans dashboard.
2. **Multi-projets** : isolation complète par client dans `clients/<nom>/` + base SQLite partagée
   avec `project_id` partout.
3. **Données réelles distinguées** : chaque artefact porte `data_nature` : `real | fixture | simulated | missing | error`.
4. **Réutilisation par adaptateurs** : les briques upstream vivent dans `adapters/`, jamais modifiées
   en place sans traçabilité (ATTRIBUTION.md + commit épinglé).
5. **Budget externe nul par défaut** : aucun appel d'API payante câblé.
6. **Orchestration par skills Devin** : l'intelligence (jugement, prioritisation) est dans les skills
   markdown ; le déterminisme (mesures, contrôles) est dans les scripts Python.

## Vue d'ensemble

```
┌────────────────────────────────────────────────────────────┐
│                        DEVIN SWE                            │
│  Orchestration intelligente via skills (.devin/skills/)     │
│  seo-cycle (maître) → seo-audit, seo-gsc, seo-content, ...  │
└──────────────────────────┬─────────────────────────────────┘
                           │ invoque
┌──────────────────────────▼─────────────────────────────────┐
│                     ENGINE (Python)                         │
│  engine/                                                    │
│   ├── db.py          SQLite + migrations                    │
│   ├── contracts.py   Schémas d'enveloppes mission (JSON)    │
│   ├── missions.py    États, étapes, reprise                 │
│   ├── opportunities.py  Scoring (inspiré open-seo/mcp-gsc)  │
│   └── gsc.py         Connecteur GSC (wrappe adaptateur)     │
└──────────┬───────────────────────────┬──────────────────────┘
           │ utilise                   │ utilise
┌──────────▼─────────────┐  ┌──────────▼──────────────────────┐
│  ADAPTERS              │  │  STORAGE                        │
│  adapters/claude_seo/  │  │  storage/marketing-studio.db    │
│   scripts Python       │  │  reports/<client>/<date>/       │
│   portés + references  │  │  clients/<nom>/ (contexte)      │
└────────────────────────┘  └─────────────────────────────────┘
           │ appelle
┌──────────▼─────────────────────────────────────────────────┐
│  APIs externes (lecture seule, gratuites)                   │
│  Google Search Console (webmasters.readonly)                │
│  PageSpeed Insights / CrUX (clé API gratuite)               │
│  Sites audités (GET public, respect robots.txt)             │
└─────────────────────────────────────────────────────────────┘
```

## Arborescence réelle

```
stadio marketing/                (racine projet — nom Windows existant conservé)
├── AGENTS.md                    Règles projet (starter kit + règles SEO)
├── .devin/
│   ├── skills/                  Starter kit (5) + Devin SEO Pack
│   ├── agents/                  researcher, reviewer, test-runner
│   └── mcp_config.json          Vide volontairement (aucun serveur MCP)
├── adapters/
│   └── claude_seo/              15 scripts portés + références + ATTRIBUTION.md
├── engine/                      Moteur Python (phase 2)
├── clients/
│   └── vintalyze/               context.md, config.json — isolé par projet
├── scripts/                     Scripts utilitaires du studio
├── storage/                     SQLite (gitignored) + backups
├── reports/<client>/<date>/     Artefacts de missions (JSON preuves + synthèses)
├── tests/{unit,integration,fixtures}/
├── docs/                        Documents de suivi obligatoires
├── upstream/                    Clones d'analyse (gitignored)
├── .venv/                       Python 3.12 (gitignored)
└── pront demarrage.md           Prompt de mission original
```

## Contrat d'enveloppe de mission (section 12 de la mission)

Chaque étape produit un JSON conforme :

```json
{
  "schema_version": "1.0",
  "project_id": "vintalyze",
  "mission_id": "uuid",
  "step": "gsc_collect | audit | opportunities | ...",
  "status": "pending | running | completed | partial | error | blocked | awaiting_validation | cancelled",
  "timestamp": "ISO-8601",
  "data_source": "gsc_api | crawl | pagespeed_api | fixture | derivation",
  "data_nature": "real | fixture | simulated | missing | error",
  "results": {},
  "evidence": ["paths/to/proof.json"],
  "errors": [],
  "warnings": [],
  "next_action": "..."
}
```

## Persistance (SQLite — entités principales)

`projects`, `gsc_properties`, `queries`, `pages`, `stats_snapshots` (par période/dimensions),
`missions`, `mission_steps`, `audits`, `issues`, `opportunities`, `recommendations`,
`articles` (+ versions), `modifications`, `validations`, `publications`, `measurements`,
`reports`, `errors`, `costs`. Détail dans `engine/db.py` (phase 2) — migrations versionnées.

## Flux du cycle SEO (seo-cycle)

```
A. INIT      charger projet/contexte/historique, générer mission_id, vérifier outils
B. MESURE    GSC → stats réelles (ou fixture marquée si pas de credentials)
C. AUDIT     page_checks/sitemap/content sur échantillon → findings prouvés
D. CONCURRENCE  SERP organique publique (analyse contenu, sans données privées inventées)
E. OPPORTUNITÉS  scoring documenté (demande/valeur/atteignabilité + quick wins GSC)
F. ACTIONS   modifications proposées (diff/branch), jamais publiées sans validation
G. QUALITÉ   reviewer indépendant + vérifications déterministes
H. ENREGISTREMENT  SQLite + artefacts reports/
I. AMÉLIORATION  comparaison avant/après aux missions suivantes (avec recul)
```

## Choix techniques validés

| Choix | Décision | Justification |
|---|---|---|
| Langage moteur | Python 3.12 (venv projet) | Scripts claude-seo natifs Python, écosystème GSC |
| Invocation scripts | `.venv/Scripts/python.exe adapters/...` direct | Prouvé — pas besoin du launcher Claude |
| Credentials | `~/.config/claude-seo/` (mécanisme upstream conservé) | Hors Git, testé, tiered |
| GSC | gsc_query.py porté + couche moteur (retry, aggregationType) | Comparaison documentée §6.5 |
| Base de données | SQLite fichier unique | Simplicité locale, suffisant MVP |
| Backend/dashboard | FastAPI + React — PHASE 5 UNIQUEMENT | Interdit avant validation moteur |
| MCP | Aucun serveur pour l'instant | YAGNI — scripts CLI suffisent, MCP stdio possible plus tard |
| Crawl massif | Non intégré MVP | Petit site — échantillonnage suffit ; LibreCrawl/advertools réservés |

## Sécurité

- Aucun secret dans Git (`.gitignore` : .env, *.local.json, storage/*.db)
- Credentials Google hors arborescence projet
- GSC lecture seule (`webmasters.readonly`) — indexing/écriture exclus du MVP
- SSRF : protection héritée de `url_safety.py` sur tout fetch
- Pas de publication/modification Vintalyze sans validation humaine explicite
- Audit de sécurité du code tiers : fait à la lecture (rapports d'analyse), pas de scripts
  d'installation exécutés aveuglément (INSTALLER_WINDOWS.ps1 lu, non exécuté — copie manuelle)
