# Roadmap — Marketing Studio multisite universel (Pianity, Vintalyze et futurs projets)

**Mise à jour du 2026-12-02 — audit statique de la branche `fix/ads-safe-campaign-creation`, commit `69038fe39208e9a9a2be7e108f7aed7a9944a0be`.**

Objectif validé : ne pas ajouter un traitement spécial Pianity. Un troisième site doit bénéficier du même moteur, du guide intelligent, des analyses Devin, des mesures, des articles et, si explicitement configurée, de la publicité. Les différences de métier, de langues, de stack, de dépôt, de déploiement et de comptes externes doivent relever de la configuration ou d'adaptateurs, jamais de conditions par nom de client dans le moteur. Chaque projet peut activer ses propres capacités ; un connecteur absent ne doit pas bloquer les autres.

Cette section est la feuille de route de référence et prime sur les anciennes instructions contradictoires ci-dessous, conservées comme historique. Les cases non cochées sont du travail à faire, non des fonctionnalités validées. Audit source ciblé transversal (backend, moteur, données, Git, Devin, frontend, Ads, tests), pas une recette Windows ni un audit exhaustif de chaque fichier.

**Reprise locale :** [passation globale Devin du 2 décembre](DEVIN_HANDOFF_GLOBAL_2026-12-02.md), couvrant toute la PR depuis Google Ads jusqu'au multisite. Les incréments fonctionnels de cette branche restent à recetter avant fusion. Priorité locale : compatibilité des missions anciennes, liaison explicite du compte Ads de Vintalyze, tests de régression et build.

## 1. Constat technique et preuves

| Priorité | Constat confirmé dans le code | Source (commit audité) |
|---|---|---|
| P0 | Création, recherche, statut et fusion de PR utilisent le dépôt Vintalyze global ; création sur master | [app.py L1590–1684](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/dashboard/backend/app.py#L1590-L1684) |
| P0 | Vérification de production utilise une URL Vintalyze globale | [production_check.py L14](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/engine/production_check.py#L14) |
| P0 | Réconciliation du guide consulte Vintalyze pour la preuve PR ; textes de fusion master | [workplan.py L705–715](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/engine/workplan.py#L705-L715) |
| P0 | Diff après commit compare master...HEAD en dur, même pour un dépôt main | [worktrees.py L100–131](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/engine/worktrees.py#L100-L131) |
| P0 | Vérification source calcule remote_matches_config par sous-chaîne/rstrip mais ne l'inclut pas dans ok | [settings.py L89–98](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/dashboard/backend/settings.py#L89-L98) |
| P0 | État guidé accepte un ID de mission sans vérifier son appartenance ; lecture active par ID seul ; endpoints manuels par ID seul et repli Vintalyze | [app.py L1377–1438](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/dashboard/backend/app.py#L1377-L1438), [L1509–1584](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/dashboard/backend/app.py#L1509-L1584) |
| P0 | Historique Devin filtrable, mais liste active backend globale ; détail/annulation/permission par run_id seul. Sessions d'analyse dans ROOT partagé ; prompt custom sans injection systématique de contexte projet dans start | [app.py L2133–2202](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/dashboard/backend/app.py#L2133-L2202), [devin_bridge.py L184–217](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/dashboard/backend/devin_bridge.py#L184-L217) |
| P0 | Ads résout le compte depuis une variable globale ou l'unique compte accessible quand le projet n'a pas de compte explicite ; création distante appelle ce résolveur | [google_api.py L90–107](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/engine/ads/google_api.py#L90-L107), [campaign_create.py L239](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/engine/ads/campaign_create.py#L239) |
| P1 | Paramètres modifient le JSON sans mise à jour DB dans cet endpoint ; upsert DB ne rafraîchit pas market/language/active. Pas de création projet dans les routes projets examinées | [app.py L98–155](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/dashboard/backend/app.py#L98-L155), [db.py L620–634](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/engine/db.py#L620-L634) |
| P1 | Indicateur fraîcheur UI chargé une seule fois depuis Vintalyze ; le frontend filtre déjà certains runs, ce qui ne remplace pas le filtrage serveur | [App.jsx L70–113](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/dashboard/frontend/src/App.jsx#L70-L113) |
| P1 | Découverte de mots-clés prend seeds/langue/pays du projet mais n'envoie pas de compte explicite à generate_keyword_ideas ; Pianity n'a pas de bloc keyword_discovery, de compte Ads ni de chemin local | [keyword_discovery.py L130–151](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/engine/keyword_discovery.py#L130-L151), [config Pianity](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/clients/pianity/config.json) |
| P2 | Exemples, aide et textes publicitaires liés à Vintalyze et master ; tests d'intégration existants principalement Vintalyze | [AdsCopilot.jsx](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/dashboard/frontend/src/pages/AdsCopilot.jsx), [Guide.jsx](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/dashboard/frontend/src/pages/Guide.jsx), [test_integration_api.py](https://github.com/netraax/studio-marketing/blob/69038fe39208e9a9a2be7e108f7aed7a9944a0be/tests/test_integration_api.py) |

Les bases existent : configurations clients séparées, project_id sur de nombreuses tables et requêtes, clé anti-doublon (project_id, mission_key), collecte GSC paramétrée, worktrees, historique Devin et contrôles Ads. Ne pas réécrire inutilement ces mécanismes.

## 2. Roadmap universelle (ordre de réalisation)

### Lot A — P0 : contrat projet et isolation des données

**Premier incrément (2026-12-02, branche de travail, à tester)** : contrôle d'appartenance des missions actives et des cinq mutations du guide, suppression du repli Vintalyze pour leur réconciliation, filtrage serveur des runs Devin actifs si projet demandé, fraîcheur GSC et remontage des écrans lors du changement de projet. Tests de régression SQLite/API ajoutés pour trois projets. Les nouveaux appels de mutation du guide exigent le paramètre project_id ; UI correspondante adaptée. Aucun lot complet déclaré terminé : les autres routes, la configuration, Git, Ads, les permissions Devin et la recette restent à traiter.
- [~] Introduire un résolveur ProjectContext unique et validé — PARTIEL 2026-12-02 : `engine/project_context.py` construit (coherence DB/config exigee, capacites gsc/git/ads/planner avec raisons honnetes, IDs non traversables, 14 tests) et cable sur les entrees sensibles (demarrage missions Devin avec contexte enrichi, refresh GSC, creation d'implementation). RESTE : cablage des autres routes au fil de l'inventaire ci-dessous. Repli master en dur supprime des worktrees (signatures explicites) et de la publication ; fusion des deux gardes pre-publication complementaires (identite stricte + evolution de base) qui s'ecrasaient depuis le merge. (ID stable non traversable, domaine/hosts autorisés, propriété GSC, marché, langues, objectifs, concurrents, chemin local, remote exact normalisé, branche, périmètre de fichiers, adaptateur de déploiement, capacités et comptes externes). Aucun fallback vers un autre projet. Identifiants inconnus ou configurations incomplètes : refus explicite des opérations concernées.
- [ ] Inventorier toutes les routes et requêtes SQL, y compris ressources enfants, liens des missions, recommandations, validations, articles, mesures, implémentations, runs, versions Ads et événements. Résoudre propriétaire côté serveur et comparer au contexte attendu ; migration avec contraintes/index/FK composites lorsque pertinents et vérification des données existantes. Ne pas assimiler ce cloisonnement logique à une isolation de sécurité entre utilisateurs.
- [ ] Vérifier sauvegarde/restauration SQLite, migrations non destructives, cohérence JSON/DB et persistance des configurations ; préserver historiques, missions et validations existants. Ne pas publier de secrets dans Git.
- [ ] Corriger sélection/lecture de mission active, opérations manuelles, annulation et permissions Devin ; supprimer les valeurs de repli client. Filtrer les runs actifs côté serveur ; lier chaque événement et chaque preuve au projet et à la mission exacts.
- [ ] Couvrir aussi les autres points d'entrée (CLI, scripts, skills/prompts, tâches planifiées et adaptateurs) par un inventaire des références codées en dur. Les références historiques et fixtures clairement nommées peuvent rester.

### Lot B — P0 : Git, Devin, publication et production

**Incrément Devin du 2 décembre (non recetté)** : les routes détail, annulation et permissions d'un run exigent le projet attendu ; les appels UI concernés le transmettent. Le démarrage valide la configuration et préfixe chaque prompt, y compris custom, par le contexte projet. Cela ne constitue PAS un sandbox OS : ACP partage encore le dossier racine et les accès de l'utilisateur. L'isolation physique et la revue des autres relations en base restent ouvertes.

**Deuxième incrément — 2026-12-02 (code, recette non exécutée)** : identité exacte GitHub, vérification des remotes lecture/push, branche de base explicite, instantané dépôt/chemin/commit pour les nouvelles implémentations, diff sur commit de base, ciblage PR et preuve de fusion par projet, contrôle head/base/dépôt/SHA et fusion conditionnée aux contrôles. Les anciennes implémentations sans instantané sont bloquées pour les opérations Git contrôlées : migration/revalidation non destructive CONSTRUITE 2026-12-02 (attestation factuelle par merge-base, clic utilisateur, jamais automatique). Pas de réattribution automatique. Les checks sans résultat ou en attente bloquent la fusion. Le cloisonnement ACP et les autres liens/permissions restent à traiter.

**Complément du même lot** : vérification production selon l'origine HTTPS du projet, redirections hors origine bloquées, contrôle manuel si la page cible n'est pas explicite ou la preuve insuffisante. Réconciliation des preuves PR/production anciennes dans les missions non terminales ; historique terminal conservé. Le périmètre des hôtes alternatifs, les adaptateurs de déploiement, la protection réseau complète et la migration/relecture des anciennes preuves restent à traiter. Vérification du SHA distant avant création PR et du résultat retourné par GitHub. Tests ajoutés mais non exécutés ; ne pas considérer le lot comme terminé.
- [ ] Résoudre dépôt/branche depuis le propriétaire de l'implémentation, pas depuis la sélection UI mutable ; figer un instantané de la cible et du commit de base pour l'approbation, diff, commit, push, PR, CI, fusion et vérification de production. Vérifier remote exact, branche, worktree et PR head/base avant chaque écriture ; refuser incohérence ou changement de cible sans revalidation.
- [ ] Comparer les diffs au bon commit de base / branche cible (y compris après commit) ; aucune preuve de fusion issue d'un autre dépôt ; erreur explicite si diff impossible.
- [ ] Exiger un chemin de travail autorisé et une correspondance exacte du dépôt distant pour les missions d'implémentation ; préserver les copies personnelles. Séparer les sessions ACP, contextes, artefacts, outils et permissions par projet ; injecter le contexte même dans les missions personnalisées ; documenter les limites réelles du partage de ROOT et des accès OS. Aucun agent d'analyse en lecture seule ne doit obtenir implicitement des accès d'écriture Ads.
- [ ] Généraliser les contrôles de production avec site_url/hosts et adaptateur de déploiement propre au projet, y compris URLs relatives, redirections, domaines inattendus, preuves CI et mesures après publication. Prévoir des adaptateurs pour Vercel et autres stacks ; si non supporté, proposer une procédure manuelle honnête et ne pas valider automatiquement.
- [ ] Conserver toutes les validations humaines existantes pour changement de code, push, PR, fusion et publication. Aucun déploiement réel dans les tests automatisés.

### Lot C — P0 : Google Ads et Keyword Planner

**Incrément du 2 décembre (non recetté)** : les opérations Ads exigent désormais `google_ads.customer_id` explicite ; suppression du repli automatique sur compte unique et variable globale. Les appels métier Keyword Planner passent un compte explicite (recherche SEO : `keyword_discovery.customer_id` ou compte Ads du même projet). Aucun ID réel deviné ni enregistré. Vintalyze et Pianity n'en ont pas dans les configs versionnées : Devin doit associer localement les comptes autorisés après vérification, avant toute nouvelle collecte. L'ancien environnement global seul ne suffit plus. Le contrôle d'association Ads refuse un compte déjà déclaré pour un autre projet. Les paramètres proposent la saisie des IDs et bloquent le remplacement d'un compte Ads déjà lié sans migration. Synchronisation : vérification du compte retourné avant persistance ; vues performance/analyse/rentabilité : filtre de compte explicite. Les anciennes données restent intactes ; attribution des faits de conversion, provenance Planner, MCC, missions Ads guidées et migrations restent à terminer. Adapter les tests existants au contrat explicite ; ne pas lever les contrôles d'écriture.
- [ ] Exiger une association explicite projet -> customer_id et, si applicable, login_customer_id MCC + profil d'authentification local autorisé. Aucun repli sur variable globale ni compte unique pour les opérations métier. Lister les comptes seulement pendant l'onboarding, avec sélection humaine et vérification de l'identité.
- [ ] Architecture recommandée : un compte publicitaire dédié par site, éventuellement sous un même MCC. Secrets OAuth/token développeur mutualisables si Google et permissions le permettent ; comptes, campagnes, données, budgets, conversions, devises et fuseaux séparés. Refuser association ambiguë ou doublon de compte entre projets dans ce modèle. Un compte partagé nécessiterait une architecture d'attribution différente, hors scope initial.
- [ ] Séparer capacité Keyword Planner/recherche SEO (lecture) de capacité Ads (lecture performance, puis écriture). Une recherche ne doit jamais activer la publicité. Adapter tous les appels, dont keyword_discovery, test-connection, sync, recherche, estimations, analyses, création et changement de statut.
- [ ] Contrôler customer_id et project_id au moment de stocker/importer/lire et lors de chaque mutation ; associer les IDs distants à l'identité de compte ; vérifier landing/hosts, devise, conversion et budget sur la bonne cible. Réviser les migrations et isoler ou mettre en quarantaine les anciennes données dont la provenance ne peut être prouvée ; ne jamais les réattribuer automatiquement.
- [ ] Conserver l'architecture Ads locale retenue (pas de réactivation du worker Windows abandonné) et les gardes applicatifs existants (politique, confirmation propriétaire, version/digest, validation préalable, création en pause, journal, idempotence, plafond). L'autorisation est liée au projet, au compte, à l'opération et au brouillon ; tout changement invalide l'autorisation. Aucune activation ni dépense réelle pendant la recette.
- [ ] Pianity et tout nouveau projet : publicité désactivée par défaut ; afficher la raison et ne pas proposer de mission Ads non réalisable. Migrer Vintalyze vers sa configuration explicite sans interrompre inutilement son historique ; tester lecture seule d'abord.

### Lot D — P1 : onboarding, SEO, articles et guide quotidien
- [ ] Écran Ajouter un site + assistant de configuration : identité, URL, propriété GSC (domaine ou préfixe), marché/langues, contexte métier, dépôt/branche/chemin facultatifs, capabilities et accès. Contrôles en lecture seule, enregistrement atomique, affichage dans le sélecteur, premier audit et import des recommandations. Autoriser un site SEO sans dépôt ni Ads ; expliquer les capacités bloquées et comment les activer.
- [ ] Généraliser collecte GSC date/query/page et combinaisons requises par les écrans ; fenêtre, fraîcheur et erreurs par projet. Jamais de fixtures présentées comme trafic réel ; ne pas confondre volumes Planner et impressions GSC.
- [ ] Configurer seed keywords, langues, marchés, concurrents, intentions, objectifs et périmètre par site. Adapter la recherche et les suggestions aux données réelles ; ne pas imposer français/France ni un seul marché. Articles : brief, versions, langue, URL, publication, suivi et mesures propres au projet ; gestion multilingue et traductions avec validation.
- [ ] Guide intelligent : utiliser les capacités disponibles, les signaux, les seuils ajustables et les preuves du projet, prioriser selon les objectifs, éviter doublons et réanalyses trop précoces, conserver le parcours guidé et lancement manuel. Les missions bloquées expliquent l'étape de configuration nécessaire ; aucun lancement implicite vers un autre site.
- [ ] UI : fraîcheur GSC, notifications, budget de temps, état guide, contexte des boutons, drafts, requêtes asynchrones et caches isolés au changement de projet ; rejeter les réponses tardives. Afficher clairement le projet, domaine, dépôt/branche et compte Ads dans les confirmations. Remplacer textes métier codés en dur par contexte et exemples génériques.
- [ ] Documenter les adaptateurs de stack/déploiement et le contrat d'ajout d'un nouveau projet. Les intégrations non supportées restent explicitement désactivées, pas simulées comme fonctionnelles.

### Lot E — P0/P1 : recette d'acceptation avant activation
- [ ] Tests unitaires, API, DB, UI et contrats d'adaptateurs avec Vintalyze + Pianity + troisième projet synthétique sans nom connu du moteur, branche non master/main, autres langues/marchés, données et IDs distants identiques entre comptes distincts. Tester aussi un site sans GSC, sans dépôt et sans Ads.
- [ ] Tests négatifs : mauvais project_id, ID appartenant à un autre projet, mission active ou run étranger, dépôt/remote/branche incorrects, PR de même numéro dans deux dépôts, changement de configuration en cours, compte Ads absent ou partagé, mauvais landing, switch UI pendant synchronisation, relance/dédoublonnage, redémarrage, erreur de collecte. Vérifier absence d'écriture et preuves exactes.
- [ ] Recette locale Windows : sauvegarde DB préalable, vérification des anciennes missions Vintalyze, collecte GSC réelle des deux projets, guide et historique indépendants, prévisualisation PR/diff et contrôles CI ; première publication réelle uniquement après validation humaine. Ads : mock/sandbox et validate_only d'abord, lecture réelle autorisée par compte ; aucune dépense de test.
- [ ] Critère de fin universel : ajouter un quatrième site compatible par configuration/onboarding uniquement, sans condition sur son nom ni modification du moteur ; mêmes capacités lorsqu'activées, mêmes garanties et historique. Les nouvelles plateformes non supportées exigent un adaptateur générique, non un fork client.
- [ ] Actualiser les guides et preuves (commit, résultats tests, captures/recette), sans déclarer un lot terminé sans exécution réussie. Priorité : bloquer les risques P0 avant de lancer les écritures Pianity.

## 3. Application à Pianity après les lots bloquants
- [x] Selon les comptes rendus historiques : projet créé, propriété GSC préfixe www validée, accès service confirmé, collecte initiale date en base, audit de dix pages enregistré. À revalider localement.
- [x] Configurer chemin local et vérifier remote Pianity, branche main, périmètre front/ uniquement ; préserver back/ et fichier de vérification Google. — FAIT 2026-12-02 : dépôt cloné dans `Desktop\Pianity-v2` (branche main), `local_path` en configuration, cible validée par `config_target` (`netraax/pianity-v2-` / main).
- [~] Collecter dimensions query/page, configurer Planner par langue/marché, importer les recommandations de l'audit dans le guide intelligent sans doublon. — PARTIEL 2026-12-02 : refresh GSC étendu aux quatre dimensions (les écrans mots-clés/pages étaient vides — correctif `app.py` + test de régression), collecte réelle des deux projets exécutée (Pianity 276 lignes, Vintalyze 556), 6 recommandations de l'audit importées sans doublon et visibles dans le guide du jour. RESTE : configuration Planner par langue/marché, en attente de l'association du compte Ads par le propriétaire.
- [ ] Priorité contenu : enrichir la page alternative FR existante, puis adapter aux cinq langues ; corrections techniques et plan blog ; suivre l'impact réel. Aucun texte de comparaison inventé.
- [ ] Réaliser une première mission guidée jusqu'à production, avec validation humaine à chaque étape requise et mesure ultérieure.
- [ ] Ads optionnel, désactivé jusqu'à configuration et validation distinctes ; aucune création de compte ni campagne dans cette mission documentaire.

---

## Historique de la roadmap Pianity (30 novembre – 1er décembre 2026)

Les étapes et observations ci-dessous sont conservées pour traçabilité. Les mentions anciennes de GSC non confirmée ou d'accès refusé sont dépassées par le compte rendu de validation ultérieur ; ne pas supprimer la propriété préfixe ni le fichier de vérification. Les anciennes cases ne constituent pas une recette actuelle.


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
