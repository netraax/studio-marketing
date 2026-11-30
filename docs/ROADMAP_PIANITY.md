# Roadmap — Ajouter Pianity au Marketing Studio

Créée le 2026-11-30. Objectif : intégrer Pianity comme second projet, **prudemment**,
en commençant par de la lecture seule.

## État d'avancement

- [x] **Étape 0 (partielle) — 2026-12-01 ~00:05** : propriété `https://www.pianity.fr/`
      **VALIDÉE** dans la Search Console via fichier HTML (`front/public/googlef622ac453f6ce54f.html`,
      commits 29bc330e puis correction 4c877e97 sur main — NE JAMAIS supprimer ce fichier,
      Google le revérifie). Déploiement Vercel auto confirmé en 2min30 — mécanisme identique à Vintalyze.
      Reste à faire plus tard : la propriété **domaine** `pianity.fr` (couvre aussi non-www) —
      nécessite l'accès Cloudflare (compte à retrouver). La collecte GSC démarre maintenant,
      **les premières données exploitables arrivent en J+2 à J+7**.
- [x] **Étape 1 (partielle) — 2026-12-01 ~00:20** : scan du site en ligne. Résultats :
  - **Redirections parfaites** : http/https/non-www convergent toutes en 307/308 vers
    `https://www.pianity.fr/` — la propriété www validée capture donc TOUT le trafic,
    la vérification domaine Cloudflare devient quasi superflue (priorité basse)
  - Homepage saine : title/meta description/canonical présents, un seul H1
  - **Site multilingue** : /en /es /de /it + /blog dans chaque langue — 40 URLs au sitemap
    (vérifier les balises hreflang à la prochaine session — non testé)
  - **Problèmes identifiés** : robots.txt vide (1 octet, pas de directive sitemap),
    aucune donnée structurée JSON-LD, attribut `lang` absent de la balise html
    (critique pour un site multilingue)
  - GSC : 64 clics / 1,11k impressions / CTR 5,8% sur 3 mois — petit volume,
    bon CTR → le levier principal est le CONTENU, pas la technique
  - **Reste à faire à l'étape 1** : analyse des requêtes GSC existantes (mots-clés,
    pages qui percent), scan des pages secondaires, audit complet

## Compléments du 2026-12-01 ~00:30 (fin de l'étape 1)

- **hreflang PARFAIT** : 6 blocs corrects sur toutes les pages testées (5 langues +
  x-default, canonicals localisés par page, H1 traduits). Le seul point technique restant :
  attribut `lang` absent du `<html>` (mineur vu la qualité du hreflang), robots.txt vide,
  pas de JSON-LD. **Conclusion stratégique confirmée : la base technique est excellente,
  le levier de Pianity est à 95% le contenu.**
- **Accès GSC pour le studio — ACTION MANUELLE REQUISE (2 min)** : le studio se connecte
  via le compte de service `marketing-studio-seo@marketing-studio-516314.iam.gserviceaccount.com`.
  Il n'a accès qu'à `sc-domain:vintalyze.fr`. Pour pianity :
  1. Search Console → propriété `https://www.pianity.fr/` → Paramètres → Utilisateurs et autorisations
  2. Ajouter l'utilisateur : `marketing-studio-seo@marketing-studio-516314.iam.gserviceaccount.com`
     avec autorisation **Complète** (ou Limitée, suffisant pour lire)
  3. Test de validation ensuite : `gsc_query.py query --property "https://www.pianity.fr/" --days 90`
  (vérifié ce soir : erreur explicite « Permission denied » tant que ce n'est pas fait)
- Note : le studio lit déjà la propriété `sc-domain:vintalyze.fr` (domaine) alors que pianity
  n'a qu'une propriété préfixe www — adapter la config du client pianity en conséquence
  (property_url = `https://www.pianity.fr/` et non sc-domain:)
- [ ] Étape 2 et suivantes : ci-dessous.

## POUR DEMAIN — session de reprise (dire : « on continue la roadmap Pianity »)

Etat des lieux : etapes 0, 1, 2, 3 FAITES. Pianity visible dans le dashboard, donnees GSC
en base, audit complet commité. Il reste :

1. **Generer les recommandations** dans le studio a partir de l'audit
   (reports/pianity/2026-12-01/AUDIT.md) — les faire apparaitre dans Validations/Opportunites,
   classees par priorite :
   - P1 enrichissement page /alternative-simply-piano-flowkey-sans-partition (FR d'abord)
   - P2 correctifs systemiques (lang html, dimensions images, titles trop longs)
   - P3 programme blog (1 article/sem)
2. **Verifier visuellement l'isolation multi-projets** dans chaque ecran
   (vue d'ensemble, mots-cles, pages, opportunites) — ne rien voir de vintalyze dans pianity
3. **Lancer la premiere mission** : enrichissement de la page alternative FR
   (meme parcours que vintalyze : validation humaine -> Devin -> relecture -> publication)
4. Collecter aussi les dimensions query/page pour pianity (la collecte initiale n'a fait
   que date) — verifier ce que l'endpoint refresh couvre et completer si besoin

Points d'attention actifs :
- branche main (pas master), propriete GSC prefixe www, backend back/ hors perimetre
- ne jamais supprimer front/public/googlef622ac453f6ce54f.html (reverification Google)
- Cloudflare : quasi superflu vu que tout converge vers www — priorite zero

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

**Découvertes du 2026-11-30 soir :**
- les DNS de pianity.fr sont chez **Cloudflare** (`jade/javier.ns.cloudflare.com`), PAS chez Vercel
- l'utilisateur a un compte Cloudflare « je crois » mais ne retrouve pas ses accès —
  aucune session active dans son navigateur
- récupération possible via « Forgot email/password » sur dash.cloudflare.com

**Deux chemins possibles :**

**Chemin A — DNS Cloudflare (le meilleur, vérifie la propriété domaine complète) :**
1. Retrouver l'accès Cloudflare (récupération d'email sur dash.cloudflare.com —
   essayer les adresses email habituelles)
2. Dans la Search Console, cliquer sur `pianity.fr` (propriété domaine) → copier le TXT
3. Cloudflare → sélectionner pianity.fr → DNS → Records → Add record :
   type TXT, nom `@`, contenu = le code Google
4. Valider dans la Search Console (propagation : minutes à heures)

**Chemin B — balise meta dans le code (plan de secours, vérifie seulement https://www.pianity.fr/) :**
1. Dans la Search Console, cliquer sur `https://www.pianity.fr/` → méthode « balise HTML »
   → copier la balise
2. L'ajouter dans le `<head>` du frontend Pianity (commit sur main → Vercel redéploie)
3. Valider une fois le déploiement en ligne
4. Limite : ne couvre que le préfixe www exact — acceptable si tout le trafic est sur www,
   à confirmer en vérifiant où pianity.fr redirige

**Ensuite patience** : Google commence à collecter des données — il faut quelques jours
pour voir les premières statistiques exploitables.

(`rien-je-suis-riche.fr` est aussi non confirmé — même logique si un jour ce projet compte.)


## Analyse des requêtes GSC — 2026-12-01 ~00:45 (étape 1 TERMINÉE)

Accès GSC confirmé fonctionnel après ajout du compte de service. Enseignements clés (90 j) :
- « pianity » = 576 imp / 52 clics / pos 2,7 — quasi tout le trafic est de marque (normal, jeune site)
- **CLUSTER STRATÉGIQUE « alternatives »** : « flowkey alternative » 120 imp pos 18,
  « simply piano alternative » pos 11, « flowkey/simply piano ou/vs » pos 27-35 —
  demande réelle, intention commerciale forte, Pianity déjà classé mais page 2
- **Première mission de contenu évidente** : pages comparatives honnêtes
  (Pianity vs Flowkey / alternatives Simply Piano) dans les 5 langues —
  cible : passer de pos ~15-20 à pos 5-8 sur ce cluster
- Bruit : « pianity nft » (homonyme NFT), requêtes errantes — ignorer

## Étape 1 — Analyse en lecture seule (sans rien installer)

- [ ] Relever l'URL publique exacte de Pianity (www ou non-www ? redirections ?)
- [ ] Vérifier le déploiement Vercel : la branche `main` déploie-t-elle en production ?
      Previews activées sur les branches ?
- [ ] Identifier la stack front précise : Nuxt (SSR) ou Vue simple (SPA) —
      **crucial pour le SEO** : une SPA Vue non-SSR est beaucoup moins bien indexée
- [ ] Vérifier l'existence d'un sitemap.xml, robots.txt, balises meta sur le site en ligne
- [ ] Premier audit SEO en lecture seule (comme le premier audit Vintalyze)

## Étape 2 — FAITE (partiellement) 2026-12-01 ~01:00

FAIT : config.json + context.md crees (clients/pianity/), projet enregistre en base,
visible dans /api/projects aux cotes de vintalyze, 25/25 tests verts.
Adapte des le depart : branche main, propriete GSC prefixe www, backend hors perimetre,
langues x5, cluster alternatives dans les objectifs.
FAIT EGALEMENT (~01:15) : premiere collecte GSC en base (28 jours reels),
vue d'ensemble Pianity fonctionnelle dans le dashboard — isolation confirmee visuellement.
Bug 'premier second projet' corrige au passage : l'endpoint gsc/refresh utilisait une
table inexistante (gsc_metrics au lieu de gsc_stats) — il n'avait jamais marche, meme
pour vintalyze (dont les donnees venaient du pipeline missions).
RESTE : enregistrer les recommandations dans le studio puis premiere mission.

## Etape 3 — FAITE 2026-12-01 ~01:40 : audit complet (reports/pianity/2026-12-01/)

10 pages auditees, 47 controles/page. AUCUN Critical/High. Conclusions cles :
- page money /alternative-... EXISTE deja mais trop mince (767 mots) — a ENRICHIR pas a creer
  (tableau comparatif + prix + pros/cons + FAQ, objectif 1800-2200 mots), puis x5 langues
- blog quasi vide (1 article/langue), index ~70 mots
- correctifs systemiques : lang html absent (10/10), dimensions images (10/10), titles trop longs (5/10)
- artefacts : AUDIT.md + JSON bruts dans reports/pianity/2026-12-01/
PROCHAINE SESSION : generer les recommandations dans le studio a partir de cet audit,
puis premiere mission = enrichissement page alternative FR.

## Étape 2bis — details initiaux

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
