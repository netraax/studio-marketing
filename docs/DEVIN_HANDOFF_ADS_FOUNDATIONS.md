# Claude Ads — reprise du premier lot hors connexion

Base main 380ff6e8ae50fe0f7ed6731805d944d8f296c3a6. Roadmap indépendante PR #2, Keyword Planner PR #1 : ne pas les fusionner automatiquement.
Ce lot commence la phase 1 de la roadmap (fondations) et anticipe une petite partie de la phase 2 (calculs).
Il n'achève PAS la phase 0/1 : pas de preuve d'isolation Windows, pas de broker, pas de runner ACP, pas d'identité humaine fiable, pas de migration métier, pas de frontend ni de connexion live. Ne pas activer de skill Ads ni de route API.

## Fichiers
- adapters/claude_ads : validateur upstream autonome conservé, licence MIT et références inertes ; pas de runtime Claude Code.
- engine/ads/policy.py : liste fermée de trois opérations locales ; n'est PAS une sandbox.
- contracts.py : brouillon structurel Google Search EUR, budget explicite en centimes, correspondance exacte/phrase, dates et domaine, digest stable. La validation ne prouve pas l'éligibilité, la pertinence des mots, le prix, le consentement, les sources ou la sécurité d'une URL externe. Aucun fetch.
- economics.py : ratios Decimal et hypothèse CPC de rentabilité, zéro dénominateur = inconnu.
- repository.py : stockage expérimental explicite de brouillons, versions immuables par triggers, partition project_id. Ne pas utiliser avec la base réelle : les triggers ne protègent pas contre un agent ayant accès SQL arbitraire. Aucun statut d'approbation ni d'exécution.
- tests/unit/test_ads_foundations.py : tests hors ligne avec SQLite mémoire, exemples fictifs uniquement.

## Reprise et vérifications
1. Lire AGENTS.md, roadmap PR #2, docs/SECURITY.md et handoff Keyword Planner. Inspecter git status, sauvegarder DB, utiliser branche/worktree et environnement de test. Ne pas écraser le travail local.
2. python -m compileall engine/ads adapters/claude_ads ; python -m pytest tests/unit/test_ads_foundations.py -q ; puis suite SEO sur DB isolée. Vérifier les copies upstream, compléter tests du validateur upstream et tests limites (type inattendu, unicité Unicode, dates, URL, quotas de stockage).
3. Audit OS : agent incapable de lire secrets, DB d'approbation, navigateur connecté ou endpoints privés ; échec de mode ACP = arrêt. Si impossibilité d'isoler, rester offline. Ne jamais confondre cwd/mode plan/allowlist Python et sandbox.
4. Concevoir la migration additive et le service protégé, preuves avant activation ; prévoir révisions et authenticité humaine avec digest exact. Pas de route de mutation, pas de jeton Ads dans l'environnement agent.
5. Après validation de ces gates, poursuivre la phase 2/3 de la roadmap : provenance mots-clés, UX guidée, intégration SEO. Les autres plateformes et skills restent en catalogue non activé. Pas de publication ou dépense, même après approbation locale.
6. Reporter commandes/résultats et limites ; revue propriétaire avant fusion.

## Résultat de test vérifié (2026-12-01)

- Le clone GitHub depuis le conteneur a échoué (DNS), mais les 5 fichiers Python engine/ads et le fichier tests/unit/test_ads_foundations.py ont été reproduits dans un répertoire isolé et leurs 6 empreintes git hash-object correspondent exactement aux blobs du commit 6d5216048355de353ab3edc2c07b952a78b90482.
- Commande exécutée : python -m pytest tests/unit/test_ads_foundations.py -q. Résultat réel : **27 passed in 0.07s**, SQLite mémoire, sans réseau et sans DB métier.
- Non exécutés : suite SEO complète, validateur upstream et ses tests, environnement Windows, intégration ACP, sécurité OS, interface et connexion Google Ads. Ces tests ciblés ne démontrent pas l'isolation d'un agent possédant un accès arbitraire au système.
- Aucun compte Google Ads, secret, site ou configuration existante modifié.
