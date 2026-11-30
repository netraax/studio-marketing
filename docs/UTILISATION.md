# Guide utilisateur — Marketing Studio

## Concepts

- **Projet** : un site client (ex: vintalyze). Contexte dans `clients/<id>/`.
- **Mission** : un cycle de travail exécuté par le moteur ou par Devin via ACP.
- **Recommandation** : une action proposée — RIEN n'est publié sans validation humaine,
  et la validation n'autorise JAMAIS automatiquement la publication externe.
- **Nature des données** : real / fixture / missing / error — affichée partout.
  Les fixtures sont exclues des vues business.

## Écrans

- **Vue d'ensemble** : KPIs 7/28/90j + courbe quotidienne — données GSC réelles (lag ~3j)
- **Mots-clés** : requêtes réelles, positions pondérées, ⚠ cannibalisation, badges Top 3/10/20
- **Pages** : performances par URL, CTR gaps surlignés
- **Opportunités** : scoring documenté (45% demande + 30% atteignabilité + 25% CTR gap)
- **Validations** : approuver/rejeter/remettre en attente les recommandations
- **Missions** : historique des cycles moteur avec étapes
- **Pilotage Devin** : lancement de missions réelles exécutées par Devin :
  cycle complet, audit, actualisation GSC, analyse concurrentielle, opportunités,
  article, optimisation page, analyse d'impact, rapport hebdo, mission libre.
  Suivi en direct : messages, réflexions, outils, permissions, tokens.
- **Articles** : propositions d'articles issues des missions

## Pilotage Devin — modes de permission

- **plan** : analyse lecture seule — aucune permission demandée, aucun effet de bord
- **accept-edits** : écriture locale autorisée — chaque outil demande approbation au premier usage
- **ask/smart** : intermédiaires
- **bypass** : INTERDIT par l'API du studio

Les demandes de permission apparaissent dans le suivi en direct : vous décidez outil par outil.

## Interprétation honnête

- Position = moyenne GSC pondérée, pas temps réel
- Clics = métrique la plus fiable ; impressions/CTR affectés par l'anomalie GSC 2025-05→2026-04
- Corrélation ≠ causation : une hausse après modification n'est pas une preuve sans recul
- Totaux site ≠ somme des requêtes (anonymisation) — le dashboard utilise les totaux réels
