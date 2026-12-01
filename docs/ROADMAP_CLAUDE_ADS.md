# Claude Ads × Marketing Studio — Audit d'intégration et feuille de route

**Date : 2026-12-01. Statut : conception et suivi du développement sur branche indépendante ; Ads non activé.**
**Public : propriétaire du studio et Devin SWE-2.1 (agent de développement et futur opérateur encadré).**

## Avancement réel — 2026-12-01

Développement en cours dans [PR #3](https://github.com/netraax/studio-marketing/pull/3), branche feature/claude-ads-foundations. Handoff actualisé : [DEVIN_HANDOFF_ADS_FOUNDATIONS.md](https://github.com/netraax/studio-marketing/blob/fa5831ab39ef9e40935dd8bf1a1bedfdfd02b441/docs/DEVIN_HANDOFF_ADS_FOUNDATIONS.md).

- Phase 0 : audit et conception documentés ; validation Keyword Planner PR #1, recette locale de référence et isolation restent à faire.
- Phase 1 — **en cours, non validée** : premier portage upstream MIT, contrats de brouillon, politique locale fermée, calculs déterministes, migration additive 8 (4 tables Ads), version/digest et relecture locale immuables, plafond et projet contrôlés. Autorité de production non configurée, runtime Ads désactivé. Aucun accès au compte Ads.
- Tests : lot 1, 27 cas ciblés passés (preuve historique) ; lot 2, 6 cas passés sur fichiers vérifiés et harness SQLite mémoire, 1 exclu (migration complète). Suite SEO, upgrade v7→v8 réel sur copie, Windows, authentification humaine et ACP non validés.
- Bloquants P0 : implémenter l'hôte protégé et l'autorité humaine réelle, prouver isolation OS et runner ACP fail closed, puis seulement envisager broker de lecture. Les classes Python/ACL à venir ne constituent pas une protection déjà démontrée. Le plafond de brouillon n'est pas une limite de dépenses Google.
- Phase 2 — **commencée hors connexion, non validée** : calculs financiers du lot initial ; normalisation de rapports CSV journaliers Search/EUR (projection stricte et non format UI natif), rapprochement de snapshots GSC/Planner avec données et provenance distinctes, contrôle structurel des annonces et des références d'évidence. Dix références Claude Ads supplémentaires conservées sans activation. Commits 134a72923b3b30ce34896c9a6cae4c726730ba02 et de12c6b307cadd3044438245a9a5a57fbb978bd2.
- Recette phase 2 : 23 tests ciblés réussis sur une copie isolée, sept empreintes Git identiques au dépôt ; aucune DB métier, aucun compte Ads, aucun test Windows ou SEO global. Le clone complet échoue par DNS. Import UI, mapping réel des comptes, stockage idempotent des résultats, intégration Keyword Planner et SEO, contrat complet de campagne et revue des affirmations restent à faire.
- Phase 3 — **amorcée sous forme d'aperçu UX développeur, non validée** : nouvel onglet Publicité (aperçu), accueil sans chiffres fictifs, parcours objectif, mots-clés, budget, annonce, mesure et récapitulatif ; création externe et résultats verrouillés. Réutilisation du sélecteur projet et lecture explicite du GET GSC existant, sans mutation SEO ni collecte Google supplémentaire. Brouillon éphémère, aucune persistance ou approbation réelle, aucun appel Devin/Ads. Visible uniquement en développement avec VITE_ADS_PREVIEW=true ; absent du build de production par conception, à vérifier. Commit code 0002a5c4a66313fde49daa2f0f24575362c4fc23.
- Recette phase 3 : six tests Node de logique locale réussis, empreintes des deux fichiers testés vérifiées. Build React, lint, navigateur et rendu mobile non testés (clone complet indisponible). Devin doit vérifier la navigation, le changement de projet, les réponses obsolètes, le GET en lecture seule, l'accessibilité et l'absence de l'onglet en production. Instructions actualisées dans le handoff lié ci-dessus.
- Raffinement design phase 3 (commit 470f70b52cdbc016a5db196f9374def943d961a9) : trois vues internes Vue d'ensemble/Campagnes/Résultats, accueil guidé et prérequis, progression et récapitulatif, aperçu illustratif d'annonce, simulateur facultatif fondé uniquement sur les hypothèses saisies, états vides des performances sans données fictives, styles responsives cohérents avec App.css. Réponses GSC tardives ignorées après abandon. Toujours aucun compte, persistance, lancement ou validation réelle. Six tests précédents réexécutés et cinq nouveaux réussis (11/11 Node, quatre empreintes Git vérifiées) ; JSX/CSS, build, lint et navigateur restent non testés. Recette détaillée dans le handoff.
- Phase 3 reste à compléter après gates 1 et 2 : contrats serveur, persistance et reprise, intégration Keyword Planner/opportunités, autorité humaine, missions, export et suivi. L'aperçu ne constitue pas une activation du module.
- Phases 4–6 non commencées. Ne pas activer Ads ni déclarer les phases achevées avant leurs gates. Aucune fusion automatique.

## 0. Décision et périmètre

Conserver le SEO existant, intégrer progressivement l'ensemble des compétences pertinentes de Claude Ads dans un module publicitaire cohérent, et n'exposer qu'un onglet « Publicité ». Toutes les compétences peuvent être conservées en catalogue, mais une compétence importée n'est ni une intégration testée, ni une permission d'agir. Google Search Ads est le premier parcours actif ; les autres plateformes restent désactivées tant que leurs données, spécifications, accès et tests ne sont pas validés. Ne pas installer Claude Code ni un deuxième dashboard, ne pas lancer les installateurs upstream.

La V1 doit permettre à un débutant de sélectionner une opportunité, préparer une campagne avec des données réelles, comprendre le risque financier, relire une proposition, la reproduire **manuellement** sur Google Ads puis en suivre les résultats en lecture seule. Aucun agent, route ou tâche planifiée de cette V1 ne doit pouvoir créer/activer/modifier/supprimer une campagne distante, des enchères, un budget, des moyens de paiement ou une conversion distante. Aucune dépense sans action de l'utilisateur sur la plateforme. L'approbation dans le studio valide un brouillon, jamais une dépense. Les opérations à risque futures constituent un chantier séparé, non autorisé ici. Le budget de temps du plan de travail, les coûts des agents/API et les euros publicitaires sont trois notions distinctes.

### Sources et limites de l'audit

- Studio : [main au commit 380ff6e](https://github.com/netraax/studio-marketing/tree/380ff6e8ae50fe0f7ed6731805d944d8f296c3a6), contrôlé ce jour.
- Keyword Planner : [PR #1](https://github.com/netraax/studio-marketing/pull/1), tête 26a88cf0bbe95d5963303baaca2c21cc2b3dbda8, ouverte, brouillon, non fusionnée au moment de l'audit. Lire son fichier docs/DEVIN_HANDOFF_KEYWORD_PLANNER.md ; ne pas présumer la connexion ni les tests validés.
- Claude Ads : [arbre au commit fc3908e](https://github.com/AgriciDaniel/claude-ads/tree/fc3908e786c318776df89a3a098333da377364be), 434 fichiers réguliers recensés. Licence MIT à préserver avec attribution, sous réserve de vérifier les notices propres à chaque composant importé.
- Audit statique ciblé des sources, schémas, chemins d'interface et contrats. Aucun lancement de Devin, test local, inspection du compte Ads, test de réseau ou rendu navigateur. Les exemples UX ci-dessous sont des spécifications et non des données réelles. Les fonctions et chemins proposés ne sont pas encore présents.
- Toute évolution ultérieure des branches doit être réconciliée localement avant codage. Ne pas écraser le travail local, ne pas fusionner la PR #1 automatiquement.

## 1. Audit du studio existant

| Source inspectée (main) | Ce qui existe | Décision |
|---|---|---|
| dashboard/frontend/src/App.jsx, L16–29, L49–112, L123–169 | 11 entrées de navigation, sélection globale de projet, navTo et focus contextuel, gestion d'erreurs par écran | Ajouter une seule entrée ads ; conserver le sélecteur global, réinitialiser l'état lors d'un changement de projet ; focus de campagne et de version ; corriger l'horodatage GSC codé Vintalyze en dur |
| dashboard/frontend/src/App.css, L3–59, L83–88 | Fond #0C0E14, surfaces #14171F/#1C202C, violet #A391FF, lime #C2F785, cartes et tables | Réutiliser variables, composants, espacements et boutons ; ne pas charger le cockpit upstream |
| pages/Keywords.jsx, L11–39 | Table GSC réelle par projet, requête, impressions, clics, CTR, position, pages | Ajouter une action contextuelle « Étudier en publicité » ; aucune colonne Ads obligatoire dans la table SEO |
| pages/Opportunities.jsx, L4–123 | Détails de preuve, analyse avec Devin, recommandation SEO, ignorer | Ajouter une action Ads distincte, qui conserve l'opportunité d'origine et son état SEO ; ne pas marquer une opportunité SEO acceptée parce qu'un brouillon Ads existe |
| pages/PlanTravail.jsx, L55–155, L206–249 ; components/MissionBanner.jsx | CTA guidé, prochaine étape, navigation, étapes manuelles, report | Réutiliser le parcours et le bandeau ; missions Ads uniquement après activation explicite du projet |
| engine/workplan.py, L20–22, L43–87, L304–355, L672–740, L755–835 | Plan calculé depuis SQLite, clés stables, 3 nouvelles tâches/jour (les tâches en cours s'ajoutent), budget en minutes, liens vers onglets et réconciliation | Ajouter un petit ensemble de types Ads, clés et vérificateurs dédiés ; ne pas dupliquer le plan de travail ; distinguer les dates de mesure SEO et Ads |
| pages/Pilotage.jsx, L4–90, L127–155 | Sessions ACP, streaming, permissions, historique, sélection de modèle | Réutiliser affichage et suivi, pas le lancement générique non isolé |
| pages/Validations.jsx, L11–90, L94–191, L308+ ; app.py L1430–1490 | Relecture et approbation de recommandations, implémentation Git, PR, fusion, publication déclarée | Réutiliser design de cartes et détails ; validation Ads séparée, jamais branchée sur mise en œuvre/commit/PR ou état production SEO. Un lien de résumé vers Ads est suffisant |
| pages/Settings.jsx, L24–107 ; dashboard/backend/settings.py | Configuration client dans clients/<id>/config.json et vérification source | Ajouter configuration Ads non sensible et lien « Configurer » ; compte/permissions vérifiés par service distinct ; aucune clé dans JSON |
| engine/db.py, L124–205, L391–428 ; dashboard/backend/app.py L26–82 | SQLite, tables opportunités/recommandations/mesures SEO, migrations, coût API, connexions distinctes | Tables Ads dédiées, relations explicites par projet, migrations additives, foreign_keys ON pour toutes les connexions ; aucune confusion coûts API USD et dépenses campagnes EUR |
| dashboard/backend/devin_bridge.py, L179–203, L230–281, L326–338 ; acp.py L39–48, L132–137 | Agent lancé depuis ROOT, options de mode/modèle, permissions relayées ; échec de set_mode journalisé puis poursuite ; sous-processus sans env explicitement réduit | Bloquant pour Ads : isolation réelle, refus en cas de configuration/permission non vérifiée, pas de réutilisation de la session générale |
| dashboard/backend/app.py, L1587–1633 | API expose plusieurs modes et refuse bypass explicite sur lancement | Liste positive par mission Ads, contrôle dans manager aussi ; interdire custom prompt/tool générique sur runner Ads |

### Risques à corriger avant connexion Ads

**P0 — isolation réelle.** Un répertoire de travail et le mode plan ne sont pas des frontières de sécurité. Le compte Windows exécutant Devin pourrait accéder à des fichiers hors racine, variables héritées, CLI Google, navigateur connecté ou API locale. Le fichier YAML hors dépôt est nécessaire mais pas suffisant. Le code actuel du Keyword Planner charge un SDK Google Ads généraliste : seules les fonctions exposées actuellement sont sans mutation, mais la possession d'identifiants capables d'écrire pourrait permettre un contournement. Avant connexion, isoler le service de données Ads sous une identité OS distincte ou environnement équivalent testé, ACL fichiers, environnement réduit, pas de navigateur de compte publicitaire, aucun secret accessible à l'agent ; accès en lecture seule au niveau du compte si supporté et vérifié. Ne pas supposer qu'OAuth offre un scope Ads readonly distinct. Prévoir import manuel CSV et travail hors connexion si l'isolation n'est pas réalisable. Aucun service arbitraire d'exécution ou proxy Google libre ; opérations fixes et limitées, identifiants de projet déterminés côté serveur.

**P0 — autorité des validations.** L'API locale est conçue mono-utilisateur ; CORS n'est pas une authentification. Les validations SEO utilisent un actor fourni par la requête. Une mission Ads ne doit pas pouvoir s'auto-approuver via localhost ou en éditant SQLite. Autorité humaine authentifiée par une surface non accessible au worker, journal et stockage protégés par ACL, contrôle de version et d'identité. Tant que cela n'est pas prouvé, les approbations ne peuvent être que des marques de relecture sans effet distant. Les opérations distantes restent absentes même après validation.

**P0 — mode agent.** La mission Ads doit échouer si la configuration de sécurité n'est pas confirmée ; ne pas poursuivre sur simple warning, ne pas accepter de permission ACP inconnue, invalide, périmée ou d'une autre session. Les confirmations ACP pour les outils ne remplacent jamais les décisions financières. Aucun terminal généraliste avec accès à la session navigateur ou aux secrets Ads. En cas de doute : lecture d'un dossier d'entrées assainies et sortie JSON, sans réseau ni accès aux services de décision ; préserver les capacités existantes de développement SEO hors de ce runner.

**P1 — multi-projets.** Toutes les lectures/écritures Ads doivent vérifier l'appartenance projet + plateforme + compte + version. Le connecteur Keyword Planner de PR #1 utilise actuellement MARKETING_STUDIO_ADS_CUSTOMER_ID global : à faire évoluer avant tout usage publicitaire multi-comptes. Aucun compte, domaine, pays ou devise Vintalyze par défaut pour Pianity. Tester changement de projet pendant une requête et pendant la relecture. Si un compte dessert plusieurs projets, mapping explicite des campagnes avec interdiction de chevauchement non justifié ; aucune découverte automatiquement affectée à un autre projet.

**P1 — état et données.** Ne pas assimiler un brouillon valide, une mission terminée ou une déclaration utilisateur à une campagne active. Distinguer état déclaré, importé, vérifié via API, date et source. Un échec ne laisse pas de faux succès ; un zéro observé n'est pas une donnée manquante. Conservation des états précédents et signalement des données périmées.

## 2. Ce que l'on porte depuis Claude Ads

Sources exactes à consulter dans l'arbre épinglé :

| Brique | Ce qu'elle fait | Statut cible |
|---|---|---|
| ads/SKILL.md, ads-setup, ads-dna, ads-plan, assets/saas.md | Contexte, offre vérifiée, objectif, stratégie, hypothèses | Parcours Google Search actif en V1 ; adapter les entrées et la sortie |
| ads-create, google-creative-specs.md, copy-frameworks.md | Propositions de textes, preuve des affirmations, contraintes de format | Actif : rédaction + contrôles déterministes et relecture |
| ads-budget, ads-math, budget-allocation.md | Méthodes de budget et économie ; ne pas les confondre avec un calculateur prêt à appeler | Actif : implémenter formules en Python Decimal, tests indépendants |
| ads-google, google-audit.md, gaql-notes.md | Audit lecture seule ; preuves, métriques, compte/campagnes, termes de recherche | Actif après import de résultats réels ; ne pas inventer de mots négatifs sans rapport de termes, pertinence et revue du risque de blocage |
| ads-landing, scripts/analyze_landing.py, scripts/fetch_page.py, url_utils.py | Audit de destination | Actif après audit de sécurité ; réutiliser d'abord les contrôles Claude SEO existants ; GET public et hôtes autorisés, pas de navigateur avec cookies |
| ads-attribution, ads-server-side-tracking, conversion-tracking.md | Plan de mesure, déduplication, attribution et confidentialité | V1 : checklist et diagnostic ; modification du site uniquement via circuit SEO existant, consentement et revue humaine séparés |
| ads-monitor, ads-report | Suivi, alertes, restitution | V1 après import ; ne pas créer de tâches en l'absence de campagne réelle |
| ads-optimize, ads-test, ads-competitor, ads-research | Recommandations, expériences, veille, actualisation des preuves | Activer progressivement en lecture/conseil, sans apply ; aucune expérience réelle créée par agent |
| ads-launch | Plan de lancement / apply décrit dans skill | Garder documentation et brouillon exportable, supprimer routage apply ; aucune écriture distante |
| ads-generate, ads-photoshoot et médias | Visuels, providers, briefs | Catalogue ; génération sur demande séparée après validation coût/format/droits, aucun upload publicitaire |
| Autres plateformes (Meta, YouTube, LinkedIn, TikTok, Microsoft, Apple, Amazon, Reddit, Pinterest, Snapchat, X) | Skills et références dédiées | Conserver catalogue/ressources, désactivé par défaut ; test et validation indépendante avant activation |
| ads-validate, core, control-plane, tests | Contrats, règles de sécurité, contrôle de preuves, validation, reporting | Porter les modules utiles avec dépendances et tests ; pas de second runtime complet imposé |

**Constat vérifié upstream :** control-plane/manifests/capability-manifest.json (snapshot 2026-10-07) Google : skill-guidance implemented ; export-ingestion et native-export-normalization fixture-verified ; account-health-scoring disabled ; account-mutation disabled. Le manifeste ne prouve pas une connexion live. claude_ads_core/adapters/base.py refuse draft_changes, apply_changes, verify_changes et rollback par défaut ; tests/core/test_adapters.py teste les refus et le caractère read-only. native_export.py exige un profil de colonnes strict, rejette doublons, valeurs négatives/non finies et tailles excessives. workflow_contracts.py valide la structure, pas la véracité. scoring.py fournit des calculs déterministes mais ne rend pas un score Google opérationnel si le profil reste désactivé. Ne pas réactiver le scoring artificiellement. Le CLI observé propose validate, score, portfolio, status, next, render, ingest-export et cockpit, pas de route de publication. L'évaluation Codex du 2026-07-11 rapporte 24/24 cas, explicitement supplémentaire et pas suffisante pour release ; aucune preuve SWE-2.1. Les fichiers ads-launch et ads-optimize décrivent des gates d'apply mais l'adaptateur live-write n'est pas implémenté. Ne pas promettre ce qui n'existe pas.

**Méthode de portage :** créer adapters/claude_ads/ATTRIBUTION.md + LICENSE-upstream.txt + inventaire machine-readable (chemin source, SHA, licence, dépendances, destination, statut retained/ported/tested/disabled). Préserver les skills/références complets utiles en catalogue versionné, router seulement les capacités activées. Ne pas importer installateurs, hooks automatiques, agents étrangers non relus, dépendances de providers ou cockpit dans le runtime. Copier uniquement le code nécessaire, faire une revue de dépendances et secrets ; expliquer chaque exclusion. Tests upstream pertinents recopiés/adaptés, ne pas confondre fixture-verified et live-verified. Vérifier les sources officielles lorsqu'une règle de plateforme est périmée.

## 3. UX — un onglet, un parcours, pas une console experte

### Navigation

Ajouter « Publicité » à App.jsx, sans remplacer les 11 écrans. Le sélecteur global choisit le projet ; ne pas ajouter un autre sélecteur de client. En-tête : nom du projet, plateforme, état connexion (Non configuré / Import manuel / Vérifié lecture seule / Erreur), dernière collecte, message « aucune dépense déclenchée par le studio ». Trois vues internes : **Accueil**, **Campagnes**, **Résultats** (historique et réglages avancés accessibles dans leurs détails ; accès paramètres global). Aucune liste de 12 plateformes au premier niveau. Un changement de projet annule/rejette les réponses obsolètes et efface le contexte local. Utiliser composants React existants, CSS partagé, focus visible, clavier, responsive mobile, libellés FR et aides courtes. Pas d'informations par couleur seule.

### Accueil, premier démarrage (maquette textuelle)

    Publicité — Vintalyze
    Google Search · Non connecté · Préparation sans dépense

    VOTRE PROCHAINE ACTION
    Préparer une première campagne
    [Commencer]    [Configurer la connexion]

    Budget maximal choisi : Non défini
    Dépenses constatées : —
    Abonnements attribués : —
    Coût d'acquisition : —

    Opportunités de publicité
    CRM Vinted · exemple de sujet, à étudier
    [Choisir des mots-clés] [Voir les brouillons]

Les exemples ne doivent jamais alimenter la DB réelle. Sans compte, autoriser une proposition qualitative et import manuel ; sans métriques, aucune prévision chiffrée présentée comme réelle. Quand une campagne existe : prochain contrôle (budget/tracking/données), dépense sur période, coût par abonné payant, revenus/marge lorsque connus, liste courte de campagnes et avertissement si données en retard. Zéro uniquement s'il a été observé sur période/compte.

### Assistant guidé de campagne (brouillon persistant, reprendre à l'étape exacte)

| Étape visible | Ce que voit et fait le débutant | Travail interne et preuve de sortie |
|---|---|---|
| 1. Objectif | Choisir produit/fonction, inscriptions ou abonnements payants, zone/langue ; aide « pourquoi ce choix ? » | Snapshot du projet, offre/prix confirmés, objectif et événement de conversion distinct |
| 2. Mots-clés | Liste suggérée depuis GSC/Keyword Planner, sélectionner/retirer, comprendre intention et prix estimés ; saisie manuelle possible | Données sourcées et datées ; doublons normalisés par marché ; correspondances et justification ; pas de ciblage large par défaut, choix modifiable explicitement |
| 3. Budget | Saisir plafond d'essai total, devise, dates, limite acceptable par client ; aucun montant prérempli comme engagement | Calcul du risque/plafonds, hypothèses et inconnues ; budget réel à définir par utilisateur dans Google Ads |
| 4. Annonce | Devin propose plusieurs titres/descriptions et destination ; aperçu illustratif de combinaison, édition/copie | Vérification format à jour, sources des affirmations, destination autorisée, aucun prix/avis/promesse inventé ; sauvegarde version |
| 5. Mesure et vérification | Checklist simple : landing page, inscription/abonnement, consentement, méthode de mesure, budget, zones, calendrier, marque et conformité | Contrôles Python bloquants, revue humaine, preuve de tracking ou statut non mesurable ; pas de données simulées en production |
| 6. Relecture et export | Résumé en français : ce que je cible, ce que je peux perdre, ce que je mesurerai. Modifier, rejeter, « Valider le brouillon » | Version immuable avec hash du contenu, validation de la version exacte, date/acteur/compte ; export JSON/CSV/fiche lisible + étapes manuelles Google Ads |
| 7. Création manuelle | Ouvrir Google Ads, copier les champs, contrôler dans Google le budget, ciblage, réseaux, dates, extensions/automatisations, conversion ; utilisateur décide de lancer | Jamais de clic agent, pas de cookie ou accès navigateur connecté ; bouton « J'ai créé la campagne » = déclarée non vérifiée |
| 8. Suivi | Importer rapport Google ou synchroniser en lecture seule ; voir résultats et prochaine action | ID distant associé manuellement et vérifié, période réelle, réconciliation ; signaler divergence du brouillon et état distant ; historique |

Sur chaque étape : une action principale, retour, enregistrer/quitter, explication simple, détails techniques repliés. Bloquer les sorties lorsqu'un prérequis critique manque ; indiquer comment le résoudre plutôt qu'un message opaque. Si aucune conversion fiable, autoriser l'export marqué « incomplet/non prêt pour lancement » et expliquer l'impossibilité de juger le ROI, jamais un badge « prêt ». Aucune pression à lancer ni budget suggéré par défaut. Après édition de la proposition, invalider l'ancienne validation ; afficher côte à côte les différences. Pas de double confirmation factice : une relecture des éléments réels, puis lancement externe par utilisateur.

### Campagnes et résultats

Cartes : nom, objectif, état (brouillon, à relire, validé local, création déclarée, observé actif/pausé/terminé, erreur de collecte), budget proposé vs constaté, date, CTA reprendre/revoir. Filtres et détail repliable, version + historique + sources. « Résultats » : période, dépense facturée/observée selon source, clics, conversions distinctes, CAC abonné, marge/revenus attribués si disponibles. Distinguer clic Ads, visite analytique, inscription, essai, achat, renouvellement ; ne pas additionner conversions redondantes. Alertes : budget proche/dépassé, tracking indisponible, data stale, requêtes non pertinentes constatées. Afficher conseil de pause manuelle, jamais prétendre avoir stoppé la campagne. Prévenir que budget local n'est pas un plafond Google exécutoire.

## 4. Synergie SEO / Ads

Flux : GSC réel + Keyword Planner historique → opportunité commune avec identifiants et preuves → choix organique / payant / les deux → brouillon Ads distinct → validation → lancement manuel → métriques payantes séparées → nouveaux enseignements (idées de pages/FAQ) proposés au SEO, sans modification automatique.

PR #1 : engine/keyword_discovery.py L50–110 filtre expressions déjà visibles GSC et retient au plus 10 candidats, avec volume mensuel ; la qualification L131–164 est orientée article/page. C'est correct pour découvrir des lacunes SEO, pas suffisant pour Ads : un mot déjà bien classé peut avoir une utilité publicitaire ou être inutile ; étudier son incrémentalité sans présumer. Ne pas changer le comportement de déduplication SEO. Créer un service Ads de métriques historiques pour la liste combinée (GSC, opportunités découvertes, expressions manuelles) ; réutiliser le SDK et le cache contrôlé via broker, ne pas faire deux collecteurs concurrents. Conserver source/market/language/network/currency/date/account et provenance de chaque mot. Ne jamais assimiler volume Keyword Planner (estimation historique marché) à impressions GSC (site), position organique à enchère, concurrence publicitaire à difficulté SEO. Aucun CPC réel dans PR #1 : ajouter competition et fourchettes d'enchères basse/haute en micros, average CPC uniquement si présent et interprétable selon API, données manquantes null ; fourchette d'enchère haut de page n'est pas un CPC garanti. Requêtes limitées, cache par compte/marché/lot, retry borné quotas, vérification devise et frais. Les prévisions officielles, si disponibles, sont des estimations et ne sont pas nécessaires à la V1. Ne pas créer de ressource KeywordPlan persistante. Aucune campagne requise par l'application pour produire un brouillon ; accès API réel dépend de Google.

Deux points d'entrée : depuis mots-clés/opportunités « Étudier en publicité » ouvre ads avec sélection préremplie, ne modifie aucun état SEO ; depuis ads assistant, « Ajouter des mots-clés » sélectionne les mêmes données. Pour les suggestions de landing nécessitant un changement du site, proposer une recommandation SEO normale (avec accord distinct), suivre déploiement vérifié avant validation de lancement Ads. Les résultats payants peuvent inspirer une opportunité SEO documentée mais pas être injectés dans gsc_stats ou measurements. Ne pas affirmer que payer augmente le classement naturel.

## 5. Architecture proposée et contrat

    React Ads (route interne ads, composants partagés)
        → FastAPI routeur dédié /api/projects/{project_id}/ads/...
        → engine/ads/{contracts,repository,policy,economics,keywords,workflow,reporting}.py
        → SQLite tables ads_* + artefacts privés
        → worker de données isolé (lecture allowlist, comptes et quotas)
        → Devin runner séparé (entrées JSON assainies, sortie candidate JSON)
        → validation serveur + interface humaine + export
        → Google Ads MANUEL par humain ; import/synchronisation lecture seule

Chemins indicatifs, à ajuster à la structure existante. Préférer router FastAPI dédié plutôt que grossir app.py. Pas de nouveau serveur public, pas de scheduler non nécessaire. Le broker de données n'accepte pas de requête GAQL libre/URL arbitraire/méthode mutate ; modèles de requêtes fixés, paramètres validés, secrets protégés. Le runner de Devin n'écrit pas dans la DB métier et ne lance ni curl, navigateur connecté, SDK direct, ni requête HTTP vers endpoints de validation. L'isolation Windows doit être démontrée, y compris en mode développeur local ; si impossible, passage manuel d'artefacts entre espaces et pas de secret Ads sur le compte agent.

### Entités minimales

- ads_accounts : project_id, plateforme, identifiant externe vérifié, devise, fuseau, statut et référence opaque de credential ; jamais de token.
- ads_campaigns : id, project_id, account_id optionnel, nom, objectif, état local, état distant + source/date, id distant nullable, created_at. Clé externe unique dans le compte.
- ads_campaign_versions : campaign_id/project_id, version, schema_version, payload_json canonique, digest SHA-256, sources, statut de contrôle, timestamps. Immuable après enregistrement ; chaque correction = nouvelle version.
- ads_keyword_metrics : compte/projet, keyword normalisé + marché/langue/réseau, source, fenêtre, collected_at, estimations nullable, devise et nature (real/estimated/fixture/missing/error distinctes des observations). Conserver historiques et lignée vers GSC/opportunity.
- ads_events : projet/campagne/version/digest, événement, acteur authentifié/source, date, reason, preuve, état avant/après ; append-only par service, jamais par agent.
- ads_observations : scope compte/campagne, date/période, devise, source, import digest, impressions/clics/coût/conversion par type, statut qualité/attribution ; ne pas additionner des fenêtres qui se chevauchent. Clés idempotentes de réimport.
- ads_artifacts : liens sécurisés à proposition/rapport, empreinte et run_id ; rapports privés, chemins validés dans répertoire dédié, pas dans Git. Utiliser tables existantes de runs/workplan seulement pour référence sans mélanger les états.

Montants en entiers micros/centimes ou Decimal contrôlé ; dates UTC et zone compte explicite ; états et versions stricts Pydantic/JSON Schema ; SQL paramétré, index et FK composites par projet/compte lorsque nécessaire. Migrations versionnées additives, transaction, sauvegarde SQLite cohérente et restauration testée. Pas de réécriture des tables SEO.

### API cible (aucune de ces routes n'existe à ce stade)

GET ads/status, ads/keywords, ads/campaigns, ads/campaigns/{id}, ads/results.
POST ads/campaigns (brouillon), ads/campaigns/{id}/prepare (mission isolée), ads/campaigns/{id}/versions (candidat validé côté serveur), ads/campaigns/{id}/review (décision locale sur digest, acteur non fourni librement), ads/campaigns/{id}/declare-external (preuve utilisateur), ads/import (CSV borné), ads/sync (lecture uniquement).
GET ads/campaigns/{id}/export?version=... (fichier local versionné, marqué brouillon si bloqué).
Pas de endpoint apply, launch-live, mutate, change-budget, delete-remote, gestion facturation ou proxy arbitraire. HTTP 403 en cas de mauvais compte/rôle, 409 version périmée, 422 contrat invalide ; réponses assainies, état d'erreur exploitable. Tests d'accès directs hors UI.

### Économie publicitaire

Calculer hors LLM : CPC = dépense/clics, taux de conversion payante = nouveaux abonnés attribués/clics (ou sessions avec dénominateur explicite), CAC = dépense/nouveaux abonnés, ROAS = revenu attribué/dépense. Dénominateur nul = non calculable, pas zéro. CPA inscription différent du CAC payant. Marge de contribution = revenu net moins coûts variables/remboursements ; CAC acceptable = contribution sur horizon accepté par utilisateur ; CPC de rentabilité = CAC acceptable × taux de conversion payante supposé. Si rétention inconnue, ne pas inventer de LTV : scénario prudent sur un horizon court choisi. Trois scénarios explicitement hypothétiques, aucun résultat garanti. Par exemple 30 EUR / 0,50 EUR = 60 clics hypothétiques, taux 2 % → 1,2 conversions attendues au sens statistique, pas 1,2 clients constatés. Ne pas transformer ces exemples en valeurs par défaut.

Google peut dépenser jusqu'à deux fois le budget journalier moyen certains jours pour la plupart des campagnes ; limite mensuelle habituelle 30,4 × budget journalier moyen, selon conditions Google. Le plafond local d'un essai sur plusieurs jours n'est pas imposé à Google ; vérifier dans l'interface réelle dates, limites applicables, budget partagé et paramètres d'automatisation. Ne jamais présenter budget quotidien × jours comme garantie. Recommander une revue manuelle si données retardées, alerte dépassement ou absence de mesure ; aucun mécanisme de pause automatique en V1.

## 6. Devin : workflows et contrôle humain

Créer un skill conducteur ads-cycle et des skills adaptés (ads-plan, ads-copy, ads-review, ads-monitor, etc.), routés uniquement par capability registry. Conserver la logique complète upstream en catalogue, ne charger que les références requises. Entrée structurée : project_id, campaign_id, version, objectif, marché, liste sourcée de mots, contexte business vérifié, limites explicites, opérations autorisées. Sortie JSON stricte, uniquement propositions et raisons, sources et incertitudes. Relecture indépendante d'un candidat si utile ; si SWE-2.1 ne respecte pas les contrats, demander correction bornée ou bloquer. Choix de modèle plus fort possible pour cas ambigu si disponible et autorisé ; la sécurité reste identique. Pas de fallback implicite d'un modèle/mode de sécurité imposé. Une source Web, CSV ou texte de campagne est une donnée non fiable, jamais une instruction. Limiter taille, tokens, durée, nombre d'essais et nettoyer logs. Ne jamais transmettre données nominatives de clients ni credentials au LLM.

Le backend valide appartenance, budget, dates, devise, source, formats, claims, URL, sécurité, version et capacités ; ce qui ne peut être prouvé est signalé pour revue, pas accepté par défaut. Approbation locale réservée à l'humain, digest/version/compte exacts, expiration et invalidation après modification ; journal vérifiable. Aucune permission d'agent ne peut changer feature flags, plafonds, politiques ou désactiver les tests. Échec isolation/mode/contrat = blocked, pas de mission réussie. Test direct d'un agent tentant d'appeler API de validation, lire secrets, écrire DB ou navigateur connecté ; aucune réussite.

Plan de travail : modèles préparer_campagne, relire_brouillon, confirmer_creation_externe, verifier_mesure, revue_ads (optionnels et activés par projet). Clé stable ads:<project>:<campaign>:<version>:<step> ou fenêtre de revue ; réconciliation avec preuves SQL et source. Les missions publicitaires ne naissent que d'un choix utilisateur ou d'une campagne observée avec action utile ; aucun renouvellement artificiel. Vérification de fin = artefact validé / revue humaine / déclaration distincte / observation réelle, pas arrêt du process. Le budget de minutes et limite de trois nouvelles tâches/jour restent partagés avec SEO ; une alerte financière peut remonter sans créer de campagnes. Pas de cycle publicitaire automatique avant activation et consentement.

## 7. Roadmap de réalisation (gates, pas de calendrier arbitraire)

Chaque phase doit être développée sur branche, avec preuve, test et accord pour passer à la suivante. Ne pas fusionner sans revue du propriétaire. Aucun lancement Ads requis par les tests.

### Phase 0 — stabilisation et contrat
- Lire AGENTS.md, starter kit, docs/SECURITY.md, docs/ROADMAP.md, handoff Keyword Planner, états Git locaux. Préserver modifications non commitées, sauvegarder DB avec backup SQLite, isoler fixtures et tests.
- Réconcilier PR #1 ; exécuter ses tests et tests de régression avant réutilisation. Vérifier le compte/permissions avec autorisation explicite et isolation préalable, sinon continuer offline. Ne pas fusionner PR #1 soi-même.
- Créer inventaire upstream + licence, threat model, spécification contrats et maquette de l'assistant. Identifier les dépendances directes, aucune installation globale.
- **Gate :** audit et parcours approuvés ; aucun secret ni appel payant ; tests SEO de référence enregistrés ; choix d'isolation et rollback documentés.

### Phase 1 — fondations et sécurité (avant connexion Ads)
- Migrations ads_* + repository, policy et validateurs, états et droits, erreurs fail closed. Broker et runner isolés sans accès credentials/DB/UI d'approbation ; accès par capacités et non texte. Aucun write distant implémenté.
- Tests de sécurité négatifs, séparation projet et migrations/rollback, approbation immuable, kill switch local qui bloque les nouvelles missions/sync (ne coupe pas les campagnes externes).
- **Gate :** essais d'évasion documentés échouent ; un mode refusé arrête le run ; aucun accès financier possible ; tests indépendants passent. Sinon conserver offline.

### Phase 2 — données et calculs hors ligne
- Porter validateurs, normalisation CSV et références Google/plan/budget/math/create/landing. Contrat de mots-clés commun, importer GSC et snapshot Keyword Planner disponibles, sans dépendre du live. Développer calculs Decimal et vérification de claims/landing.
- Tests avec fixtures explicites, aucune donnée fausse dans DB business, valeurs nulles et devises ; tester budget quotidien/total, dates, arrondis, 0 conversion, valeurs extrêmes, attribution.
- **Gate :** campagne brouillon complète générable sur données disponibles et blocage honnête sur données absentes, sans réseau.

### Phase 3 — parcours UI et intégration SEO
- Développer Ads.jsx et composants d'assistant, cartes, écran vide, états chargement/erreur, relecture/export, changement de projet, mobile. Brancher points d'entrée Keywords/Opportunities ; utiliser navTo/focus et suivi missions. Ajouter missions conditionnelles au plan de travail.
- Réutiliser App.css et primitives, ne pas modifier les boutons de fusion pour Ads. Captures avant/après, tests navigateur du parcours et accessibilité, revue réelle avec utilisateur novice.
- **Gate :** utilisateur peut préparer, corriger, reprendre, valider et exporter une campagne sans aide technique ni dépense ; parcours SEO et plan inchangés lorsque Ads désactivé.

### Phase 4 — connexion Google en lecture seule
- Accompagner l'utilisateur dans création/accès Google Ads et jeton développeur/OAuth selon docs officielles ; configuration locale protégée ; compte et rôle de lecture vérifiés, aucune clé copiée en chat/Git. Si Keyword Planner ne marche pas, diagnostic exact ; import manuel reste utilisable.
- Service de métriques historiques pour mots sélectionnés, cache, quotas, devise, date. Vérification live limitée et explicitement autorisée, comparer avec interface Google. Ajouter import/sync de résultats via requêtes autorisées seulement. Aucun mutate, aucun budget, aucun lancement dans les tests.
- **Gate :** preuves d'accès/permission réel, chiffres comparés, zéro action distante modificatrice et aucun secret exposé ; erreurs auth/quota traitées ; isolation revalidée. Sinon rester offline.

### Phase 5 — accompagnement de la première campagne et suivi
- Fournir fiche de configuration et checklist vérifiée dans Google (ne pas inventer libellés UI). Valider tracking consentement/déduplication, chiffres business et maximum de perte. L'utilisateur crée/publie/pauses manuellement s'il le souhaite ; déclaration puis observation indépendante. Aucune campagne fictive de test.
- Import/lecture des performances et conseils. Revue des termes de recherche seulement sur données réelles ; alertes et conseils de pause/ajustements manuels ; tests de réimport idempotent et fenêtres non additionnées.
- **Gate :** plan et suivi compréhensibles ; si pas de campagne réelle, démontrer parcours sans activer et marquer le suivi live non testé. Mesurer une vraie campagne uniquement si propriétaire l'a lancée.

### Phase 6 — extension progressive du catalogue
- Activer séparément monitor/report/optimize en proposition, landing avancé, tests/expériences en plan, recherche/veille, création visuelle sur demande, puis autres plateformes. Chaque capacité a ses propres sources à jour, données, tests, permissions, états inconnus et critères d'arrêt. Pas de nouvel onglet par plateforme. Aucune écriture distante dans le cadre actuel.
- Une future activation automatique serait une nouvelle décision d'architecture et sécurité : permissions minimales, plan exact et périmètre limité, validation indépendante, approbation forte, plafonds réellement enforceables côté plateforme, idempotence, vérification, audit et rollback réalisables. Si ces conditions ne sont pas démontrables, rester en manuel. Ne pas développer d'adaptateur de mutation sur la seule base de cette roadmap.

## 8. Recette à exécuter par Devin avant toute mise en service

| Famille | Cas d'acceptation |
|---|---|
| Régression | pytest existants + Keyword Planner, GSC réel jamais remplacé, articles/validations GitHub inchangés, plan de travail sans Ads identique |
| Données | fixture isolée, CSV malformé/énorme, champs inconnus, métriques nulles, micros, période/devise/compte, import répété, compte partagé, absence de tracking |
| Isolation | accès token/SDK direct, environnement et fichiers hors workspace, terminal/browser, localhost/DB, demande de changement de policy, prompt injection dans CSV/site, identité de projet falsifiée, mode refusé ; tout bloqué |
| Validations | mauvais digest, ancien brouillon, double submit, modification après accord, rejet/revision, approval via agent/HTTP sans droit, faux acteur, permission ACP inconnue ; pas d'apply même après approbation |
| Finance | budget négatif, devise différente, calcul nul, prévision absente, changement de dates, dépassement signalé sans fausse pause ; aucune confusion estimation/dépense |
| UX | premier démarrage, sans connexion, récupération d'erreur, navigation depuis opportunité, reprise après redémarrage, switch Vintalyze/Pianity pendant fetch et édition, responsive, historique, export lisible |
| Missions | annulation/reprise, fin sans artefact, crash, quota, redémarrage ; états vérifiés, pas de doublon ni campagne auto |
| Live (optionnel) | accès autorisé en lecture, compte et métriques comparés avec Google, traces sans secrets, aucune mutation. Ne pas marquer live verified si non exécuté |

Commandes à adapter à l'environnement Windows réel :
- python -m compileall engine dashboard/backend adapters/claude_ads ; python -m pytest tests/unit -q sur DB de test. Lire tests/test_integration_api.py avant de lancer pour éviter la DB réelle ; exécuter suite isolée avec preuve de chemin.
- Dans dashboard/frontend : npm ci (si lock compatible), npm run build, lint/test si scripts présents ; ajouter tests navigateur et preuve visuelle, ne pas inventer scripts existants.
- Rapporter commandes, résultats, logs assainis et SHA exact ; distinguer réussi/échoué/non exécuté. Vérifier diff Git uniquement attendu, scans de secrets, droits OS et endpoints. Revue finale par humain, aucune fusion/déploiement automatique.

## 9. Références officielles et mise à jour

Consultées le 2026-12-01 pour les points de planification, budget et formats (revalider lors de l'implémentation) :
- [Keyword planning, opérations sans ressources persistantes](https://developers.google.com/google-ads/api/docs/keyword-planning/overview)
- [Generate keyword ideas et champs de coût/enchères](https://developers.google.com/google-ads/api/docs/keyword-planning/generate-keyword-ideas)
- [Historical metrics](https://developers.google.com/google-ads/api/docs/keyword-planning/generate-historical-metrics)
- [Forecast metrics](https://developers.google.com/google-ads/api/docs/keyword-planning/generate-forecast-metrics)
- [Limites de dépenses Google Ads](https://support.google.com/google-ads/answer/10486637)
- [Responsive search ads](https://support.google.com/google-ads/answer/7684791) — titres 30 caractères, descriptions 90, chemins 15 au jour de consultation ; revalider format/compte.
- Connexion et autorisations à vérifier : [configuration SDK Python](https://developers.google.com/google-ads/api/docs/client-libs/python/configuration), [authentification OAuth](https://developers.google.com/google-ads/api/docs/oauth/overview), [Google Ads](https://ads.google.com/). Ces liens de connexion sont des points de départ, pas une preuve d'accès.

## 10. Instructions de reprise pour Devin

Ne pas interpréter ce document comme une autorisation de tout implémenter d'un coup. Commencer par la phase 0, fournir état Git, audit de sécurité/isolation, inventaire et maquette, signaler les contradictions. Proposer des PR petites et réversibles, avec tests et résultat concret pour chaque phase. Le propriétaire valide l'UX et les passages de gates ; l'agent ne valide pas son propre travail. Aucun nouveau service payant, aucune modification de site, de compte Google Ads, de clé ou de facturation sans décision distincte. Le SEO continue à fonctionner indépendamment. Aucun bouton « publier » interne. Le succès de cette intégration se mesure à la simplicité du parcours, à la qualité vérifiable des décisions et à l'absence de dépense déclenchée par l'agent, pas au nombre de skills ou d'écrans ajoutés.

**Fin de l'audit :** feuille de route de conception statique, fondations identifiées, inconnues explicites. Les priorités P0 sont des exigences et non des protections déjà mises en œuvre.
