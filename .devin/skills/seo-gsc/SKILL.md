---
name: seo-gsc
description: Consulter les données Google Search Console d'un projet (ou vérifier l'état de la connexion). Lecture seule.
argument-hint: "<project_id> [periode: 7|28|90]"
triggers:
  - user
  - model
---

# Données Google Search Console — lecture seule

## Vérification préalable — TOUJOURS

```
.venv/Scripts/python.exe engine/gsc.py
```

Affiche le tier de credentials. Tier -1 = aucun credential : NE PAS prétendre
pouvoir collecter. Renvoyer vers docs/BLOCKERS.md (procédure OAuth ou service account).

## Collecte (28 jours par défaut, query+page)

Via le moteur (recommandé — persisté en base avec prévention des doublons) :

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe engine/missions.py run <project_id> --fixture
```

Ou directement pour une requête ad hoc (credentials réelles requises) :

```
.venv/Scripts/python.exe adapters/claude_seo/scripts/gsc_query.py --property sc-domain:<domaine> --days <n> --dimensions query,page --json
```

Périodes utiles : 7, 28, 90 jours. Les données GSC ont ~3 jours de retard —
les périodes récentes sont incomplètes : le signaler dans toute comparaison.

## Règles d'interprétation (exigées par la mission)

- Position = MOYENNE, pas temps réel. Ne jamais moyenner des moyennes :
  utiliser les agrégations de l'API ou les totaux site (requête sans dimension).
- Requêtes anonymisées : les totaux par requête sous-comptent — les totaux site
  (dimension vide) sont la référence. Les distinguer dans tout rapport.
- Distinguer : valeur nulle / donnée absente / erreur de collecte / fixture / réel.
- Anomalie GSC documentée : impressions/CTR/positions affectés du 2025-05-13
  au 2026-04-27 (les clics non affectés) — prudence sur les comparaisons de périodes.
- CTR est un ratio — ne pas le moyenner naïvement entre requêtes.

## Sortie

Marquer chaque donnée : `[réel]` / `[fixture]` / `[absent]` / `[erreur]`.
En mode fixture, la seule conclusion permise : validation technique de la chaîne.
