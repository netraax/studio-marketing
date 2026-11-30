# Roadmap — Ajouter Pianity au Marketing Studio

Créée le 2026-11-30. Objectif : intégrer Pianity comme second projet, **prudemment**,
en commençant par de la lecture seule. Rien n'est commencé — ceci est le plan.

## Étape 0 — Comprendre la Search Console (AVANT TOUT)

Dans la Search Console il y a **deux types de propriétés** :

- **Propriété « domaine »** (`pianity.fr`) — couvre TOUT : www, non-www, http, https,
  tous les sous-domaines. **C'est la bonne, celle qu'il faut.**
- **Propriété « préfixe d'URL »** (`https://www.pianity.fr/`) — ne couvre que cette URL exacte.
  Redondante quand on a la propriété domaine. À ignorer (ou supprimer, sans conséquence).

**Constat critique sur la capture : `pianity.fr` est NON CONFIRMÉ.**
Google ne sait pas encore que ce site est le vôtre — **aucune donnée n'est collectée**.
Tant que ce n'est pas vérifié, le studio n'aura rien à analyser.

### Action manuelle requise (vous seul pouvez la faire)

1. Dans la Search Console, cliquer sur `pianity.fr` (propriété domaine)
2. Google donne un **enregistrement TXT** à ajouter dans la zone DNS du domaine
3. Aller chez le registrar/hébergeur DNS de pianity.fr (où le domaine a été acheté —
   ou dans Vercel si les DNS y sont gérées) et créer l'enregistrement TXT fourni
4. Revenir dans la Search Console et cliquer « Valider »
5. Délai de propagation : quelques minutes à quelques heures

**Ensuite patience** : Google commence à collecter des données — il faut quelques jours
pour voir les premières statistiques exploitables.

(`rien-je-suis-riche.fr` est aussi non confirmé — même logique si un jour ce projet compte.)

## Étape 1 — Analyse en lecture seule (sans rien installer)

- [ ] Relever l'URL publique exacte de Pianity (www ou non-www ? redirections ?)
- [ ] Vérifier le déploiement Vercel : la branche `main` déploie-t-elle en production ?
      Previews activées sur les branches ?
- [ ] Identifier la stack front précise : Nuxt (SSR) ou Vue simple (SPA) —
      **crucial pour le SEO** : une SPA Vue non-SSR est beaucoup moins bien indexée
- [ ] Vérifier l'existence d'un sitemap.xml, robots.txt, balises meta sur le site en ligne
- [ ] Premier audit SEO en lecture seule (comme le premier audit Vintalyze)

## Étape 2 — Configuration du projet dans le studio

- [ ] Créer `clients/pianity/config.json` (modèle : `clients/vintalyze/config.json`) —
      adapter : URL du site, dépôt `netraax/Pianity-v2-`, **branche par défaut `main`**
      (et non master comme Vintalyze — point d'attention dans le code de fusion)
- [ ] Créer `clients/pianity/context.md` (description du business, cibles, concurrents)
- [ ] Brancher la Search Console de `pianity.fr` (propriété domaine) — même mécanisme
      d'authentification que Vintalyze
- [ ] Vérifier que le sélecteur de projet dans la barre latérale affiche les deux projets
      et que les données restent bien isolées (test multi-projets réel — jamais fait)

## Étape 3 — Première collecte et audit réel

- [ ] Lancer la collecte GSC pour pianity (lecture seule)
- [ ] Lancer l'audit technique complet
- [ ] Examiner les recommandations générées — NE RIEN approuver encore
- [ ] Comparer avec l'état réel du site (les recommandations sont-elles justes ?)

## Étape 4 — Premier cycle de publication (le vrai test)

- [ ] Choisir UNE correction simple et sûre pour le premier cycle
- [ ] Suivre le parcours complet : implémentation → relecture du diff → commit → push → PR
- [ ] Vérifier que les contrôles Vercel s'affichent pour Pianity comme pour Vintalyze
- [ ] Vérifier le blocage de fusion si build en échec
- [ ] Fusionner, vérifier en production, constater la mesure avant/après
- [ ] Noter tout ce qui coince — ce sont les correctifs « premier second projet » à faire

## Points d'attention connus (à ne pas oublier)

- **Branche `main` ≠ `master`** — le code de fusion/PR doit utiliser la branche par défaut
  du dépôt, pas une valeur en dur
- Le déploiement backend (`back/`, Procfile) est indépendant du front Vercel —
  le SEO concerne le front, ne pas toucher au backend
- Fichiers sensibles repérés : `back/.env.production` dans le dépôt — à surveiller,
  ne jamais les inclure dans les missions d'implémentation
- Ne jamais travailler sur une copie locale non dédiée — même discipline worktree
  que pour Vintalyze
- Les mesures avant/après par projet restent séparées — vérifier l'isolation

## Hors scope (pour plus tard, pas dans cette intégration)

- `rien-je-suis-riche.fr` (troisième projet éventuel)
- Suppression de la propriété redondante `https://www.pianity.fr/` dans GSC (cosmétique)
- Adaptation à d'autres stacks (WordPress, Shopify…)
