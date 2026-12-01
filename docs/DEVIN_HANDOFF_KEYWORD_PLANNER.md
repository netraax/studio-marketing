# Mission Devin — reprise et validation de Keyword Planner

## 1. Périmètre et état réel de la livraison

Branche du **Marketing Studio** : feature/keyword-planner-discovery.
Base initiale : main, commit 380ff6e8ae50fe0f7ed6731805d944d8f296c3a6.
Le premier commit d'intégration est 237a92ca1d37f0c9323d14fdb228bc26bfd53579.
Lire le diff complet de la branche, AGENTS.md et docs/KEYWORD_DISCOVERY.md.

Le code est écrit et versionné, pas validé en exécution locale. Les tests ajoutés
n'ont pas été exécutés par ChatGPT, le build frontend n'a pas été vérifié et aucune
connexion réelle Google Ads n'a été établie. Ne pas présenter ces étapes comme réussies.

Objectif : terminer le portage sélectif du script Claude SEO Keyword Planner (MIT,
commit 5d7d85ef32ade08dd4265cb678af8357ca6e6098) dans le studio existant.
Ne pas installer Claude Code, Zens Ink ni d'autres dépôts dans cette mission.

## 2. Protection de l'installation locale

- Depuis le dépôt studio-marketing, inspecter git status et les différences locales.
- Faire git fetch origin. Récupérer la branche existante dans une copie de travail
  dédiée ou un worktree. Ne jamais écraser les modifications locales non commitées.
- Identifier la venv et les commandes de démarrage déjà utilisées sous Windows.
- Sauvegarder la base SQLite via l'API SQLite backup ou après arrêt propre du serveur.
  Tester d'abord avec une copie locale séparée, pas la base active. Vérifier que les
  scripts et le backend utilisent réellement la copie avant de lancer des tests.
- Aucun accès en écriture aux dépôts Vintalyze/Pianity ni à leur production.
- Ne pas fusionner main, déployer, ou modifier la configuration GitHub sans accord.

## 3. Cartographie des changements

- adapters/claude_seo/scripts/keyword_planner.py : appel en lecture de GenerateKeywordIdeas.
- engine/keyword_discovery.py : configuration projet, collecte, déduplication,
  qualification des candidats et CLI status/discover/qualify.
- dashboard/backend/app.py : API de collecte et présentation, validation obligatoire
  avant création d'une recommandation.
- dashboard/frontend/src/pages/Opportunities.jsx : bouton de collecte, filtre de source,
  volume mensuel estimé, qualification et actualisation de liste.
- engine/workplan.py : réutilisation de la revue d'opportunités existante, sans augmenter
  la limite habituelle de nouvelles missions.
- .devin/skills/seo-discovery/SKILL.md et seo-cycle/SKILL.md : mode opératoire de Devin.
- clients/vintalyze/config.json : cinq graines de recherche initiales, France/français.
- tests/unit/test_keyword_discovery.py : tests avec base temporaire, sans réseau.
- engine/dedup.py : correction de la sélection des colonnes utilisées lors de la fusion
  d'une recommandation existante; contrôler également cette non-régression.

Le type keyword_discovery utilise la table opportunities et evidence_json.
Aucune nouvelle table n'est nécessaire pour cette version. Le score interne initial 0
signifie « non évalué » et doit apparaître comme tel, pas comme une mauvaise opportunité.
Ne jamais comparer directement volumes Ads, positions et impressions GSC.

## 4. Tests techniques à effectuer

Depuis la racine, adapter les chemins à l'installation réelle :

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-keyword-discovery.txt
.\.venv\Scripts\python.exe -m compileall engine dashboard/backend adapters/claude_seo/scripts
.\.venv\Scripts\python.exe -m pytest tests/unit/test_keyword_discovery.py -q
~~~

Exécuter ensuite la suite existante adaptée à la base de test; lire les tests
d'intégration avant de les lancer, car certains accèdent à la DB réelle.
Pour le frontend, utiliser les scripts réellement définis dans package.json :

~~~powershell
cd dashboard/frontend
npm ci
npm run build
~~~

Vérifier en plus, en ajoutant des tests ciblés si nécessaire :

- Absence SDK, absence identifiants, accès refusé, quota, timeout : aucun candidat
  inventé, aucune régression de GSC, aucun secret dans les réponses.
- Mock du client Google Ads : requête Google Search, langue/zone correctes, limite
  d'idées et traitement des erreurs, distinction volume absent/volume positif.
- Vérifier les IDs France/français contre les références officielles Google Ads.
- Déduplication intercollectes, protection des candidats ignorés et acceptés,
  préservation de la qualification et isolation entre projets. Vérifier qu'une
  requête déjà connue via GSC n'est pas réinsérée comme nouvelle demande.
- Ajouter un test de déduplication de recommandation et préservation de son statut.
- Vérifier l'évolution du marché/langue : ne jamais écraser silencieusement les preuves
  d'un autre marché. Vérifier la gestion des graines, des limites et des appels répétés.
- Génération de recommandation refusée tant que Devin n'a pas qualifié le candidat;
  vérifier côté API et interface. La qualification doit justifier l'intention,
  les sources réelles et l'action article/page existante. Aucun changement du site.
- Test de l'écran Opportunités, filtre Keyword Planner, volumes estimés, actualisation
  après mission Devin, navigation et mission journalière de revue dans la copie.
- Vérifier que le cycle hebdomadaire sans accès Ads continue normalement.
- Vérifier que les tâches existantes, validations, articles, historique et mesures GSC
  fonctionnent toujours sur la copie de la base.

## 5. Activation Google Ads — étape nécessitant l'utilisateur

La connexion Search Console déjà configurée ne suffit pas. Préserver strictement son
authentification, ses scopes et son compte de service.

Consulter les documents officiels à jour :
- https://developers.google.com/google-ads/api/docs/get-started/dev-token
- https://developers.google.com/google-ads/api/docs/client-libs/python/configuration
- https://developers.google.com/google-ads/api/docs/keyword-planning/generate-keyword-ideas

Expliquer à l'utilisateur les prérequis et l'obtention du jeton développeur,
du compte client Ads et des autorisations OAuth adaptées (ou service account
si réellement pris en charge par la configuration et le compte).
Ne pas présumer qu'un jeton de test permet Keyword Planning sur un compte réel.
Ne créer aucune campagne, aucun budget, aucune dépense publicitaire.

Utiliser un fichier google-ads.yaml indépendant, hors du dépôt :
%USERPROFILE%\.config\marketing-studio\google-ads.yaml
et la variable locale MARKETING_STUDIO_ADS_CUSTOMER_ID.
Option : MARKETING_STUDIO_ADS_CONFIG pour un chemin externe différent.
Ne jamais demander à l'utilisateur de coller des secrets dans Devin/ChatGPT;
le guider vers la configuration locale et les flux OAuth officiels. Ne pas journaliser
les identifiants, jetons, ni les traces SDK pouvant contenir des données sensibles.

Vérifier la configuration, puis seulement après autorisation :

~~~powershell
.\.venv\Scripts\python.exe -m engine.keyword_discovery status vintalyze
.\.venv\Scripts\python.exe -m engine.keyword_discovery discover vintalyze
~~~

Le premier statut confirme uniquement les prérequis locaux. Seul un appel réussi
sur un compte réel permet de déclarer la connexion validée. Si l'accès n'est pas
accordé, conserver le module indisponible et poursuivre les tests sans réseau.
Ne pas enregistrer les mocks en base réelle.

## 6. Critères de livraison

- Tous les tests applicables passent, avec commandes et résultats exacts.
- Le dashboard garde ses écrans actuels; la découverte alimente les opportunités,
  puis la revue existante, la recommandation et la validation humaine.
- Aucun score de difficulté SEO inventé, aucune garantie de classement.
- Les données GSC et les anciennes recommandations restent intactes.
- Les éventuels défauts trouvés sont corrigés sur cette branche, avec tests.
- Fournir un bilan distinct : tests réussis, échoués et non exécutés, état réel de
  l'accès Ads, limites, instructions utilisateur, fichiers modifiés.
- Mettre à jour les documents de suivi du projet. Commit uniquement sur la branche
  de fonctionnalité conformément à l'autorisation donnée. Ne pas fusionner sans
  validation explicite de l'utilisateur; laisser la PR en brouillon si un blocage subsiste.

Une réussite technique hors connexion n'est pas une collecte de mots-clés réelle.
