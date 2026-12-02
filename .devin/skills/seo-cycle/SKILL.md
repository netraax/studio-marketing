---
name: seo-cycle
description: Skill maître — orchestrer un cycle SEO complet pour un projet (ANALYSER → AGIR → MESURER). Usage principal du studio.
argument-hint: "<project_id> [--fixture]"
triggers:
  - user
---

# Cycle SEO complet — orchestration intelligente

Tu orchestres un cycle SEO complet pour le projet demandé (ex: `vintalyze`).
Tu mobilises les scripts, skills et sous-agents nécessaires SANS que l'utilisateur
détaille chaque étape. Mémoire permanente : SQLite + `reports/` + `docs/`.

## Étape A — Initialisation

1. Lire `clients/<project_id>/config.json` et `context.md` — contexte métier, contraintes.
2. Exécuter le moteur (il gère init + gsc_collect + audit + opportunities + persistance) :

```
PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe engine/missions.py run <project_id> --no-fixture
```

(Le cycle du Studio utilise toujours `--no-fixture`. `--fixture` est réservé à un test explicitement demandé, jamais à une actualisation réelle.)
3. Lire les enveloppes produites dans `reports/<project_id>/<date>/step_*.json`.

## Étape B/C/D — Analyse (le moteur a collecté ; toi tu juges)

1. **GSC** : si `data_nature=real`, analyser tendances/requêtes/pages en progression/baisse.
   Si `fixture`, le dire clairement et ne tirer aucune conclusion business réelle.
   Si `error`, rapporter l'erreur exacte et proposer la correction (voir docs/BLOCKERS.md).
2. **Audit** : si l'étape audit est `blocked`, exécuter d'abord le skill `/seo-audit`
   sur le site (échantillon 4-8 pages), puis relire les artefacts.
3. **Concurrents** (étape volontairement non automatisée) : pour les 2-3 requêtes
   prioritaires identifiées, analyser la SERP Google publique avec web_search :
   quels types de pages rankent, quels angles, quels contenus absents de chez le client.
   NE JAMAIS inventer de statistiques privées des concurrents. Respecter les limites de collecte.

## Étape E — Opportunités (scoring moteur + ton jugement)

Pour chaque opportunité du top moteur, produire la fiche complète exigée par la mission :
requête, page, données, intention de recherche, problème/opportunité, action recommandée,
impact potentiel, effort, valeur commerciale, niveau de confiance, risques, métrique à surveiller.
Prioriser les actions utiles et réalistes — pas les optimisations superficielles.

## Complément optionnel — découverte Keyword Planner

Uniquement en cycle réel (pas en fixture), lire le skill /seo-discovery.
Si la configuration locale est disponible, lancer une collecte bornée une fois dans ce cycle.
En cas d'absence d'accès ou d'erreur, poursuivre le cycle GSC sans fixture de découverte.
Les candidats alimentent l'onglet Opportunités, pas les publications.

## Étape F — Préparation des actions (AUCUNE publication)

Selon les opportunités :
- amélioration de pages existantes EN PRIORITÉ (ne pas créer d'article si une page
  existante peut être améliorée — vérifier cannibalisation détectée par le moteur)
- titres/métadonnées améliorés : propositions concrètes prêtes à valider
- correctifs techniques : instructions précises (sitemap, canonical, schema.org)
- briefs d'articles UNIQUEMENT si nécessité démontrée
- si le dépôt du site est accessible ET autorisé : branche dédiée ou diff — JAMAIS de
  fusion/publication/déploiement sans validation explicite de l'utilisateur

Enregistrer chaque action proposée comme `recommendation` (statut `pending`) —
distinguer impérativement proposé / validé / publié.

## Étape G — Contrôle qualité

- Faire relire les livrables éditoriaux par le sous-agent reviewer si disponible
  (sinon subagent_explore) : exactitude, pertinence métier, duplication, liens, risques.
- Interdit : faux témoignages, statistiques inventées, techniques manipulatrices.
- Vérifier toute affirmation factuelle sur le produit avec le contexte client.

## Étape H — Enregistrement

Le moteur a déjà persisté : mission, étapes, stats, opportunités.
Compléter : synthèse lisible dans `reports/<project_id>/<date>/MISSION-<id>.md` avec
décisions, opportunités prioritaires, actions proposées, validations attendues,
prochaines actions. Mettre à jour `docs/PROJECT_STATUS.md` si étape significative.

## Étape I — Mesure et amélioration continue

Si des missions précédentes existent (`engine/missions.py status <project_id>`) :
- charger les actions précédentes et leur statut réel (publié ou non — ne pas confondre)
- comparer les stats avant/après UNIQUEMENT sur des périodes comparables et complètes
- NE PAS attribuer automatiquement une évolution à une action SEO par simple succession
- tenir compte du recul disponible ; les mesures sans recul restent « en attente »
- avant de reproposer une action, vérifier son historique, les preuves de publication et les mesures existantes ; une action déjà publiée n'est pas à refaire sans signal nouveau et justification documentée.
- ne pas fabriquer une mission pour remplir la journée ; si les données sont insuffisantes, conserver le suivi en attente.

## Restrictions absolues

- Lecture seule sur les APIs Google. Aucune API payante. Aucune publication automatique.
- Aucune donnée simulée/fixture présentée comme réelle — le dire à chaque fois.
- Une étape en échec n'est jamais un succès : rapporter honnêtement.
- Si bloqué (credentials, accès) : documenter dans docs/BLOCKERS.md et poursuivre
  les étapes indépendantes possibles.
