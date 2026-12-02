# Devin — passation globale Marketing Studio — 2 décembre 2026

## Mission et limites

Reprendre **l'intégralité de la branche** `fix/ads-safe-campaign-creation` (PR [#4](https://github.com/netraax/studio-marketing/pull/4)), et non uniquement les derniers changements multisite. Base de comparaison : `28a6380`. Dernier commit fonctionnel à la rédaction : `b76ae0b`. Vérifier le HEAD réellement récupéré et signaler tout changement ultérieur.

Objectif propriétaire : un Studio simple, utilisable au quotidien, avec un parcours guidé, un copilote Ads qui s'appuie sur les données marketing et une validation humaine claire des dépenses et des publications. Le moteur doit être universel, non codé spécialement pour Vintalyze et Pianity. Ne pas reconstruire ce qui fonctionne déjà. Ne pas réintroduire le chantier de sécurité Windows abandonné (voir [ADS_GATE1_WINDOWS.md](ADS_GATE1_WINDOWS.md)). Ne pas réinitialiser les ACL, modifier les comptes Windows ni supprimer les identifiants déjà configurés.

**Les commits de cette session sont des modifications de code et de documentation, pas une recette réussie.** Aucun résultat complet de tests Windows, build frontend, test réel Devin ACP ou test de mutation Google Ads n'est disponible pour cette version. Ne pas annoncer une fonctionnalité validée avant preuve. Ne rien fusionner dans main, ne rien publier et ne déclencher aucune dépense réelle pendant la recette.

## 1. Reprise locale et protection des données

1. Lire [ROADMAP_PIANITY.md](ROADMAP_PIANITY.md) (roadmap universelle), [ADS_DEVIN_RECETTE.md](ADS_DEVIN_RECETTE.md) (recette Ads détaillée), [INSTALLATION.md](INSTALLATION.md) et [ADS_GATE1_WINDOWS.md](ADS_GATE1_WINDOWS.md) (historique, non chantier à relancer).
2. Depuis le dépôt local du Studio : `git status --short`, `git branch --show-current`, `git remote -v` (ne pas reproduire de secret éventuel), `git fetch origin`, puis examiner `git log --oneline 28a6380..origin/fix/ads-safe-campaign-creation` et le diff. Préserver les modifications locales. Utiliser une branche locale dédiée ou un worktree si nécessaire, sans écraser la copie personnelle.
3. Avant de lancer le serveur, faire une sauvegarde cohérente de la base réelle SQLite et des configurations locales (arrêt du Studio et sauvegarde des fichiers associés ou API backup SQLite). Vérifier que la copie est restaurable. Ne pas remplacer la base réelle par une fixture. Si un worktree dédié est utilisé, vérifier le chemin de base et des fichiers locaux : ne pas confondre une base vierge avec la base de l'utilisateur.
4. Réutiliser le venv existant, les credentials Google Search Console/Ads et les accès Git/Devin existants. Ne jamais afficher, copier dans Git, modifier sans nécessité ou transmettre des secrets. Relever versions Python, Node, SDK Google Ads, Git et CLI Devin.
5. Conserver le serveur sur loopback. Tester d'abord sur base de recette isolée et mocks. Un test nécessitant une API réelle doit être identifié et séparé des tests hors réseau.

## 2. Inventaire de la branche et recette par fonctionnalité

### A — Google Ads : création et exploitation contrôlées
Commits de référence : `812e676..4ecf3d1`. Reprendre les scénarios détaillés du fichier ADS_DEVIN_RECETTE.

- Lecture et synchronisation des campagnes, métriques, devises, dates, filtres, conversions et états.
- Brouillon versionné, relecture locale, digest, jeton propriétaire, validation API sans écriture (validate_only), création atomique en PAUSED, partial_failure=False, réservation anti-doublon avant l'appel distant.
- Budget quotidien, date, fuseau, ciblage, mots-clés, RSA, stratégie d'enchères, CPC manuel et devise conformes au SDK réellement installé.
- Parent PAUSED, enfants configurés sans diffusion possible sous parent en pause. Activation et suspension distinctes après relecture de l'état réel. La pause doit rester disponible pour une campagne distante connue selon le contrat existant, même si le brouillon a changé.
- Tester jeton manquant/incorrect, brouillon modifié, version/digest périmés, erreur SDK, validation refusée, délai d'attente et résultat incertain, double clic et concurrence, réponse distante incohérente. Aucun renvoi automatique d'une mutation incertaine ; afficher une instruction de réconciliation claire.
- Vérifier que les boutons correspondent à des actions réelles et que Devin ne peut pas confondre préparation et autorisation propriétaire. Ne pas contourner le jeton, les règles locales ni les contrôles de budget pour faire passer les tests.
- Vérifier précisément le statut réel du compte, les droits API et le mécanisme de provisioning existant sans modifier les permissions ni activer une écriture en production. Une validation API réussie n'est pas une création ni une campagne active.
- Tests SDK de création/statut : mocks d'abord. Une création/activation/pause distante de recette nécessite un compte de test non facturable autorisé ; si indisponible, noter BLOQUÉ. Aucune campagne facturable créée ou activée pendant cette mission.

### B — Copilote et analyse de campagnes
Références : `abebaac..d99f7f1`.

- Vérifier le copilote dans les six étapes de création : recommandations fondées sur les données du projet, conseils budget/CPC, objectifs, ciblage, mots-clés, annonces, suivi et contrôle final ; ne pas inventer de chiffres.
- Vérifier la distinction impressions GSC / volumes Keyword Planner, les marchés/langues réellement sélectionnés, enchères et plages, montants en micros, estimation, CPC manuel et textes adaptés au métier.
- Tester une campagne en cours et une campagne terminée, une campagne sans clic ou sans conversion, plusieurs périodes et une campagne inconnue. Vérifier filtres projet/compte/campagne/période, CPC/CPA/ROAS si calculables, limites d'interprétation, recommandations et sauvegarde des enseignements sans fusion indue des campagnes.
- Vérifier que les conseils sauvegardés réapparaissent dans la préparation suivante, seulement lorsqu'ils sont pertinents pour le projet/compte/marché. Le copilote doit rester léger : pas de chatbot ni nouveau fournisseur IA imposé.
- Vérifier cohérence des sources et cas où les conversions ne sont pas encore attribuables au bon compte. Ne pas présenter la rentabilité d'un autre compte.

### C — Devin : interruption, reprise, navigation et historique
Références : `21dedac..e27fcd1`, `7c9c0a5..a9de3d8`.

- Lancer une mission de recette et interrompre le processus/serveur dans un environnement contrôlé. Vérifier état récupérable, historique, événements, dernier contexte, reprise sans doublon et distinction relancer/reprendre/abandonner. Ne pas dupliquer une publication ou une mutation.
- Vérifier les missions anciennes, notamment celle interrompue signalée par le propriétaire. Conserver historique, preuves, modifications et worktree. Les boutons doivent expliquer le prochain geste.
- Vérifier accueil Aujourd'hui, missions actives et futures, notifications/indicateurs latéraux vers l'onglet requis, actions rapides, accès à l'historique et à la conversation Devin. Ne pas supprimer l'accès aux détails ou analyses manuelles.
- Actualisation du plan : un seul cycle concurrent par projet, erreurs explicites, historique conservé, proposition de nouvelles missions sans effacer les anciennes ni multiplier les doublons.

### D — Google Search Console et guide intelligent
Références : `0a0e4e0..69038fe`.

- Bouton d'actualisation directe GSC, récupération réelle des fenêtres date (90 j) et query/page (28 j), stockage idempotent, gestion des erreurs JSON/API et dates réellement retournées. Pas de fixture dans les résultats réels, pas de token Devin pour une collecte directe.
- Rejouer les seuils dans [ADS_DEVIN_RECETTE.md](ADS_DEVIN_RECETTE.md) : visibilité faible, baisse de clics, opportunités proches des premières positions, actions déjà publiées à mesurer, clics Ads sans conversion. Tester seuils limites, données insuffisantes, fenêtres comparables, date de dernière collecte, absence de propriété.
- Chaque mission indique raison, preuve, action Devin présélectionnée et prochaine étape. L'analyse terminée doit être reliée à la bonne mission, avec réutilisation des recommandations sans doublon. Le guide ne doit pas proposer d'action inaccessible sans expliquer la configuration nécessaire.
- Tester Vintalyze, Pianity et projet fictif : aucune statistique, recommandation, mission ou preuve d'un autre projet. Changer de projet pendant une collecte et pendant un run.

### E — Multisite : isolation et Git/production
Références : `990a2de..bb90684`, `f39145a`, `b76ae0b`.

- Les missions actives et mutations du guide exigent le projet attendu ; détail/annulation/permission Devin vérifient également le projet. Tester ID étranger, ID inexistant, projet absent, changement de projet pendant le polling, historique filtré et accès normal au bon projet.
- Le démarrage Devin valide le projet et ajoute le contexte aux prompts personnalisés et standards. Vérifier domaine, propriété GSC, dépôt, branche et périmètre frontend réellement transmis. ACP partage encore le dossier racine : ce contexte ne constitue pas un sandbox. Ne pas prétendre avoir une isolation OS ou une séparation de secrets garantie.
- Git : dépôt normalisé exact, remotes lecture/push, branche principale explicite, instantané dépôt/chemin/commit de départ des nouvelles implémentations. Tester master, main et une branche arbitraire, remote presque identique, fork, HEAD changé, branche divergente, PR étrangère, checks absents/en attente/échoués et SHA incohérent. Tester les opérations Git avec doubles locaux, sans push ni fusion réels.
- Production : vérifier le domaine configuré, les pages et origines exactes, redirections hors origine, preuves insuffisantes, vérification après publication, anciens liens. Ne pas valider une autre page ou un autre site.
- **Compatibilité importante : anciennes implémentations sans target_repo/target_local_path/base_commit.** Les opérations contrôlées peuvent être bloquées tant que la cible n'est pas attestée. Préserver les enregistrements et les worktrees. Préparer une revalidation/migration non destructive : relever remote/branche/commit et preuves de provenance, comparer au projet propriétaire, faire relire le diff et confirmer la cible. Si provenance non attestable, laisser historique visible et proposer résolution manuelle ; ne pas inventer de base de commit ni réattribuer au projet sélectionné.
- Couvrir les relations enfants et les autres routes encore non auditées, cohérence JSON/SQLite, suppression des replis client codés en dur. Une correction doit être générique et accompagnée d'un test troisième site.

### F — Multisite Google Ads / Keyword Planner : action locale nécessaire

Le nouveau contrat exige un compte explicite. Le compte global `MARKETING_STUDIO_ADS_CUSTOMER_ID` et la sélection automatique du compte unique ne sont plus un fallback métier. Aucun ID réel n'a été ajouté aux configs versionnées. Cela signifie que Vintalyze doit être associé à son compte avant de reprendre les synchronisations.

- Dans Paramètres du projet Vintalyze, renseigner l'identifiant du compte Ads existant **après vérification humaine de son identité**, en réutilisant les credentials déjà configurés. Ne pas recréer une clé ou un compte Google sans raison. Vérifier la persistance locale.
- Keyword Planner peut utiliser `keyword_discovery.customer_id` explicite ou le compte Ads explicitement lié au même projet. Sa capacité de recherche ne doit pas activer les campagnes. Vérifier que l'ancien contrôle de variable d'environnement dans l'adaptateur ne bloque pas abusivement une configuration explicite.
- Pianity reste sans publicité tant qu'un compte dédié n'est pas autorisé. Tester un site sans compte : blocage Ads lisible, SEO utilisable. Ne pas associer le compte Vintalyze à Pianity pour faire passer un test. Tester le rejet d'un même compte publicitaire déclaré sur deux projets, et d'un remplacement de compte déjà lié.
- Le filtre de compte a été ajouté aux vues de performance/analyse/rentabilité et aux enseignements issus des synchronisations. Vérifier que le compte renvoyé par Google correspond au compte attendu avant insertion. Tester campagne ID identique sur deux comptes, ancien historique avec autre compte, aucune sync, sync erreur et données réelles non supprimées.
- Restant : provenance des anciennes données Planner et faits de conversion, filtres des missions publicitaires guidées et autres requêtes SQL, gestion MCC et autorisation du compte enfant, tests des changements concurrentiels, migration des configurations/anciens historiques et gestion des capacités dans l'UI. Un ID saisi seul ne prouve pas l'autorisation Google. Vérifier séparément les permissions et conserver les écritures bloquées si doute.
- Ne pas rendre les autres capacités SEO dépendantes d'Ads. Les comptes distincts peuvent partager les mécanismes d'authentification existants si autorisés, pas les statistiques ou budgets.

## 3. Commandes et méthode de test (Windows)

Depuis la racine du Studio, adapter le venv aux chemins réels. Avant de lancer pytest, inventorier les tests et neutraliser les appels distants via mocks/fixtures ou isoler les tests d'intégration réels.

```powershell
.\.venv\Scripts\python.exe -m compileall -q engine dashboard/backend
.\.venv\Scripts\python.exe -m pytest --collect-only -q
.\.venv\Scripts\python.exe -m pytest tests/unit -q
.\.venv\Scripts\python.exe -m pytest -q
Set-Location dashboard/frontend
# npm ci si un lockfile compatible existe ; sinon respecter le mode d'installation existant
npm run build
npm run lint
Set-Location ../..
```

Si le chemin tests/unit ou le nom du venv diffère, utiliser la structure réelle. Rechercher les nouveaux tests multisite, Git/production, Devin scope, guide intelligent, GSC, Ads et Keyword Planner ; ne pas limiter la recette aux seuls tests ajoutés. Vérifier aussi les tests d'intégration existants sur une base temporaire.

Démarrer ensuite le dashboard avec `start-dashboard.bat` après reconstruction du frontend. Exécuter un parcours complet de recette UI sans publication : Aujourd'hui → mission → Devin → relecture → contrôle Git simulé ; SEO direct ; brouillon Ads → conseils → validation simulée ; changement de projet. Tests réels en lecture seule uniquement après vérification de la propriété/du compte. Ne pas déclarer une campagne créée avec un mock.

## 4. Suite de la roadmap après stabilisation

- Priorité 0 : corriger les régressions de cette branche, restaurer le parcours des anciennes missions, terminer le contrat projet et les vérifications des relations/permissions, rendre les états d'erreur compréhensibles.
- Priorité 1 : terminer le lot Ads/Planner (provenance compte, capacités, filtres, MCC si requis), puis le parcours guidé universel.
- Priorité 2 : assistant Ajouter un site (nom, ID stable, URL, propriété GSC, langue/marché, objectifs, concurrents, dépôt, branche, chemin local, périmètre, capacités optionnelles et validation des paramètres). Ne pas imposer Ads ou Git à un site qui ne les utilise pas.
- Priorité 3 : recette avec trois projets, dont un fictif configuré sans toucher au moteur. Démontrer création de configuration, redémarrage, données distinctes, guide, recommandations, capacités absentes, changements de projet et absence de régression Vintalyze/Pianity.

## 5. Livrable de Devin

Créer un rapport daté dans docs ou reports de recette, sans données sensibles, indiquant :
- SHA testé, environnement, sauvegarde et procédure de retour arrière ;
- commandes et résultats exacts (réussis/échoués/ignorés), build/lint, écarts entre baseline et branche ;
- matrice A–F : PASS / FAIL / BLOQUÉ / NON TESTÉ et preuves, y compris les tests réels en lecture seule distingués des mocks ;
- anomalies reproduites, correctifs minimaux avec commits, limites et décisions restant au propriétaire ;
- état précis de chaque lot de la roadmap et prochaine action utilisable dans le Studio.

Ne pas prétendre que des cases sont terminées parce que du code existe. Mettre à jour la roadmap et les documents contradictoires. Proposer le rapport et les commits au propriétaire avant toute fusion. Si un test réel est impossible, le noter et indiquer comment le réaliser sans dépenser ni risquer les données.
