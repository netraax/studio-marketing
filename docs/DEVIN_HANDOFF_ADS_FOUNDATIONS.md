# Claude Ads — reprise des fondations hors connexion

Base main 380ff6e8ae50fe0f7ed6731805d944d8f296c3a6. Roadmap indépendante PR #2, Keyword Planner PR #1 : ne pas les fusionner automatiquement.
Le premier lot commence la phase 1 de la roadmap (fondations) et anticipe une petite partie de la phase 2 (calculs).
À la fin du premier lot, la phase 0/1 n'était PAS achevée : pas de preuve d'isolation Windows, pas de broker, pas de runner ACP, pas d'identité humaine fiable, pas de migration métier, pas de frontend ni de connexion live. Ne pas activer de skill Ads ni de route API.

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


## Mise à jour — lot 2, phase 1 (2026-12-01)

Code du lot 2 : b95fb7b48006b8930b83fa910e4f2b6e7f8ec3dc. PR #3, même branche feature/claude-ads-foundations. Roadmap PR #2 et Keyword Planner PR #1 restent indépendants.

### Livré
- engine/db.py : migration additive 8, tables ads_project_policy, ads_campaigns, ads_campaign_versions, ads_review_events. Pas d'insertion par défaut, pas de modification des tables SEO, pas de credential ni identifiant distant. FK composites et triggers interdisant UPDATE/DELETE des versions et relectures. Moteur historique de migration inchangé.
- engine/ads/campaign_store.py : autorité injectée par futur hôte protégé, refus par défaut, projet actif et politique locale activée, plafond lu depuis SQLite et domaine configuré, transactions BEGIN IMMEDIATE, contrôle optimiste de révision et digest. Une correction crée une nouvelle version, même en revenant au contenu d'une version ancienne ; sa relecture ne s'applique pas. Répétition identique de la version courante sans doublon. Relecture locale liée à projet, campagne, version, digest, décision et motif, acteur issu de l'autorité (pas du candidat). Pas de statut de publication.
- engine/ads/runtime_gate.py : autorité de production non configurée, runner, lecture et écriture distantes bloqués. Aucun SDK, endpoint, écran, broker ou skill Ads activé. Politique désactivée par défaut, aucun setter public.
- tests/unit/test_ads_campaign_store.py : sept tests, autorité synthétique uniquement.

### Recette réellement exécutée
Le clone complet n'était pas disponible (DNS). Les cinq fichiers campaign_store.py, runtime_gate.py, contracts.py, policy.py et test_ads_campaign_store.py dans une copie isolée ont les mêmes empreintes git hash-object que les blobs du commit b95fb7b. Migration 8 copiée dans un harness SQLite mémoire minimal (projects et gsc_stats), pas le moteur de migration complet. Commande réexécutée : python -m pytest tests/unit/test_ads_campaign_store.py -q -k 'not migration_additive_and_idempotent'. Résultat : **6 passed, 1 deselected in 0.04s**. Le septième test et la migration intégrale ne sont pas validés. Les 27 tests du lot 1 sont un résultat historique distinct. Aucun test de la DB réelle, de Windows, d'ACP, de connexion Ads ni de régression SEO complète.

### Reprise obligatoire avant clôture phase 1
1. Récupérer PR #3 dans une copie de travail isolée, lire AGENTS.md et roadmap PR #2, contrôler git status et le chemin DB, sauvegarde SQLite cohérente puis restauration sur copie. Ne pas lancer get_connection() sur la DB métier avant recette. Vérifier le chemin de migration du backend (app.py utilise sa propre connexion) et PRAGMA foreign_keys sur toutes les connexions.
2. Sur copie : python -m compileall engine/ads adapters/claude_ads engine/db.py ; python -m pytest tests/unit/test_ads_foundations.py tests/unit/test_ads_campaign_store.py -q ; suite SEO sur DB isolée. Ajouter upgrade v7→v8 avec données SEO préexistantes, migration répétée, restauration, FK composites et integrity_check. Tester changement de plafond, projet désactivé, acteur invalide, décisions/requêtes concurrentes, accès direct. Tests intégration uniquement après vérification de leur DB.
3. **P0 encore à implémenter et prouver :** hôte de confiance distinct du compte de Devin, ACL OS, entrée/sortie bornées, identité humaine et autorisations liées à version/digest/décision/motif, refus des demandes expirées/rejouées, journal protégé. L'autorité ne doit pas être contrôlée par HTTP, JSON candidat ou agent. Tester accès SQLite arbitraire (DROP/REPLACE inclus), fichiers, variables héritées, navigateur, localhost et SDK. Les triggers et classes Python ne constituent pas une sandbox. Le plafond est local au brouillon, pas un plafond de dépenses Google. reviewed_local ne signifie ni prêt à lancer ni autorisation de dépenser.
4. **P0 encore à implémenter et prouver :** runner ACP Ads séparé et contraint, arrêt si mode ou isolation non confirmé, sans fallback ; broker de lecture à opérations fixes seulement après preuve d'isolation et autorisation propriétaire. Kill switch sur nouvelles tâches et lectures, ne prétend pas arrêter une campagne externe. Maintenir runtime_gate bloquant tant que ces conditions ne sont pas démontrées. Aucune route d'écriture distante ni moyen de paiement accessible.
5. Ne passer aux phases suivantes qu'après validation humaine de ces gates. Comptes, métriques, observations, import/sync, interface et enrichissement Keyword Planner sont des travaux ultérieurs. Rapporter SHA, commandes, résultats réussis/échoués/non exécutés. Ne pas fusionner automatiquement les PR ni toucher aux sites/compte Ads.

**Statut : phase 1 avancée, non clôturée.** Les fondations de persistance et de relecture sont codées ; l'hôte de confiance, l'isolation effective et le runner sécurisé ne le sont pas. Aucun accès publicitaire ni changement de main.

## Phase 2 — premier lot hors connexion (2026-12-01)

PR #3, commits 134a72923b3b30ce34896c9a6cae4c726730ba02 (code) et de12c6b307cadd3044438245a9a5a57fbb978bd2 (références). Travail indépendant du gate phase 1, qui demeure BLOQUANT. Ne pas activer de route, de skill, de service ou d'accès Ads.

### Livré
- engine/ads/report_import.py : normalisation en mémoire d'une projection CSV journalière Google Search v1 explicitement définie (colonnes GAQL, EUR, UTF-8/BOM, 2 Mo, 10 000 lignes, plage bornée, identifiants numériques, périmètre compte/campagnes, grain jour/campagne unique, coûts en micros entiers, conversions décimales, empreinte SHA-256 du fichier). Provenance fixture/user_import distincte ; aucune preuve automatique d'authenticité. Coverage_complete porte sur les lignes attendues, ne prouve pas que les métriques sont définitives. Conversion générique Google ≠ abonnement, CAC et abonnés restent null. Aucune écriture SQLite, aucun upload, aucun appel API. Ce n'est PAS encore un import direct des exports localisés Google Ads.
- engine/ads/keyword_inputs.py : rapprochement de snapshots déjà agrégés et fournis par le futur hôte fiable. Normalisation Unicode, déduplication stricte par source, vérification projet/marché/langue/date et séparation GSC observé vs estimations Keyword Planner. Les mots déjà présents dans GSC peuvent être étudiés côté Ads. Aucun appel à GSC/Planner, aucune lecture de la DB, aucun changement d'état des opportunités SEO. Les valeurs ne sont pas authentifiées par cette fonction. Pas de CPC, score de rentabilité ou classement inventé.
- engine/ads/copy_review.py : contrôle structurel conservateur des titres/descriptions, longueurs, doublons, caractères et références d'évidence autorisées. Ne prouve ni la véracité de l'annonce, ni son éligibilité Google, ni la disponibilité de la destination. Toujours launch_ready=false ; revue humaine, règles officielles à jour, vérification des claims requises.
- Dix fichiers supplémentaires upstream MIT en reference_only (conducteur ads, landing, attribution, tracking, monitor, report, optimize et trois références Google/budget/conversions). Non activés. ATTRIBUTION.md actualisé. Le parseur est une adaptation locale de la méthode upstream et non une copie complète de l'adaptateur. Portage exhaustif non terminé.

### Recette
Dans /tmp/ads_phase2, Python 3.13.5 et pytest 9.0.2 : python -m pytest tests/unit/test_ads_phase2.py -q => **23 passed in 0.05s**. Les empreintes Git des trois modules, du test et de leurs trois fichiers dépendants correspondent exactement aux sept blobs GitHub du commit de12c6b. Aucun test live ni DB métier. Le clone complet GitHub échoue par DNS depuis le conteneur ; suite SEO complète, Python Windows cible, migration intégrale et validation des modules upstream non exécutées. Les résultats précédents 27 + 6 sont historiques, pas une exécution globale.

### Suite pour Devin
1. Toujours terminer et prouver les gates phase 1 avant tout raccordement. Récupérer PR #3 sur copie, lire roadmap PR #2, contrôler PR #1 séparément, protéger travail local et sauvegarder DB. Ne pas fusionner automatiquement.
2. Exécuter python -m compileall engine/ads adapters/claude_ads puis python -m pytest tests/unit/test_ads_foundations.py tests/unit/test_ads_campaign_store.py tests/unit/test_ads_phase2.py -q dans environnement isolé. Suite SEO/upgrade v7→v8 et recette Windows comme indiqué au lot 2. Aucun test n'exige une campagne réelle.
3. Compléter tests de robustesse des entrées (CSV quoting/encodage, taille/limites, valeurs de type inattendu, fuseau réel validé côté hôte, provenance, dates périmées, collisions Unicode, absence d'évidence ou contenu hostile). Traiter csv.Error, UnicodeError, TypeError/KeyError en erreurs contrôlées à la future frontière API. Associer projet/compte/campagne depuis une autorité fiable ; aucune valeur candidate ne peut décider de ce mapping. Contrôler dates, timezone, devise et réseau. Ne pas additionner snapshots qui se chevauchent ; ajouter tables d'observation, import digest et idempotence sur DB de test ; décider comment traiter révisions/retards d'attribution. Garder la source brute privée.
4. Fournir le chemin utilisateur concret pour exporter un rapport Google Ads et mapper les colonnes FR/EN vers la projection stricte, avec aperçu et refus des ambiguïtés ; tester des exports anonymisés réels autorisés. Aucun faux import présenté réel.
5. Adapter le snapshot GSC du endpoint /api/projects/{project_id}/keywords et les preuves de Keyword Planner PR #1 côté hôte, sans modifier dédup SEO. Le Planner actuel ne donne que le volume et écarte les termes GSC ; prévoir historique dédié aux mots sélectionnés, sources/compte/marché/langue/réseau/devise/date et estimations d'enchères quand disponibles. Pas de réseau avant gate. Ne pas inventer les CPC.
6. Construire ensuite le contrat complet de proposition (texte, sources par claim, page, budget/scénarios, objectif et suivi) et relier version/digest à la totalité du document, pas seulement au contrat de brouillon actuel. Utiliser les contrôles SEO existants pour landing, vérifier specs officielles, consentement et conversions, implémenter calculs/scénarios financiers complémentaires et tests. Rien ne peut être marqué prêt au lancement sur seule validation structurelle.
7. Achever inventaire et portage utile des références/validateurs upstream, sans hook, provider, cockpit ou écriture distante ; tests indépendants puis UX phase 3 après accord. Toute autre plateforme reste désactivée.
8. Rapporter tests, SHA et limites ; aucune fusion, déploiement, connexion à Google Ads ou dépense sans décision séparée du propriétaire.

**Statut : phase 2 commencée, non terminée ; phase 1 toujours non validée.** Le code est hors connexion, sans intégration au dashboard ni exécution Devin. Aucune modification de main, PR #1, du SEO ou des sites.
