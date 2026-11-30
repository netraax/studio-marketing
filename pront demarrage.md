
## PRÉREQUIS PRIORITAIRE — DEVIN STARTER KIT

Le dossier `DEVIN-STARTER-KIT` est déjà présent à la racine du projet Marketing Studio.

Tu n'as pas besoin de le rechercher sur GitHub ou dans mes autres projets.

Avant de commencer le développement :

1. Lis intégralement `DEVIN-STARTER-KIT/README_COMMENCER_ICI.md`.
2. Lis `DEVIN-STARTER-KIT/PROMPT_PREMIER_DEMARRAGE.md`.
3. Inspecte `AGENTS.md`, les skills, les sous-agents et la configuration MCP.
4. Adapte les règles du kit au Marketing Studio.
5. Intègre les fichiers nécessaires à la racine du projet sans écraser les configurations existantes.
6. Vérifie que les skills et sous-agents sont réellement reconnus par Devin.
7. Utilise le profil technologique SaaS Python / React / API présent dans `PROFILS_TECHNOLOGIQUES.md`, si adapté à l'architecture retenue.

### Skills existants à conserver et exploiter

- initialiser-projet
- audit-projet
- debug-racine
- reprise-mission
- verification-finale

### Sous-agents existants à conserver et exploiter

- researcher : analyse des dépôts GitHub et recherche des composants réutilisables.
- reviewer : vérification indépendante des implémentations et de leur sécurité.
- test-runner : exécution des tests et collecte des preuves de fonctionnement.

Ne recrée pas ces skills ou sous-agents sous d'autres noms.

Le Devin Starter Kit doit constituer la fondation méthodologique du projet. Le Devin SEO Pack doit constituer sa couche d'expertise spécialisée.

Les deux doivent fonctionner ensemble.

L'installation locale du kit et le développement du Marketing Studio sont autorisés par cette mission. Les installations de dépendances externes, connexions privées, dépenses et opérations irréversibles restent soumises aux règles d'autorisation du kit.

Vérifie les chemins `.devin/skills/`, `.devin/agents/` et les éventuelles conventions plus récentes avant toute adaptation.

Une fois l'initialisation et la vérification du kit effectuées, commence la phase 1 du prompt principal.

# MISSION — CRÉATION DU MARKETING STUDIO / SEO STUDIO

## 1. Ton rôle

Tu es l'architecte logiciel, le développeur principal et le responsable de l'intégration technique d'un nouveau projet nommé **Marketing Studio**.

Ta mission est de concevoir et développer un studio SEO intelligent, modulaire, évolutif et piloté par Devin SWE.

Tu dois utiliser au maximum les composants open source existants, les adapter à ton environnement et éviter de redévelopper des fonctionnalités déjà disponibles.

Tu es responsable de la réalisation technique effective du projet, et pas uniquement de sa conception ou de la rédaction de recommandations.

Tu dois cependant travailler progressivement, tester chaque brique et valider son fonctionnement avant de passer à la suivante.

## 2. Vision du projet

Le Marketing Studio doit devenir un environnement de travail permettant à Devin SWE de piloter et d'améliorer continuellement le référencement naturel d'un site Internet.

Le premier projet géré sera :

- Nom : Vintalyze
- Site : https://vintalyze.fr
- Activité : SaaS destiné notamment aux vendeurs Vinted.
- Marché initial : France.
- Langue principale : français.
- Objectif : augmenter la visibilité sur Google et attirer des visiteurs susceptibles de devenir des utilisateurs et des abonnés.

Vintalyze propose notamment des fonctionnalités d'analyse de boutiques, d'étude de marché, de gestion commerciale, de synchronisation et de publication d'annonces.

Le Marketing Studio doit être un projet indépendant du dépôt GitHub de Vintalyze.

Il devra pouvoir accueillir ultérieurement plusieurs sites Internet, chacun disposant de son propre contexte métier, de ses propres données, de ses identifiants, de sa stratégie et de son historique.

Ne développe pas une architecture exclusivement dédiée à Vintalyze.

## 3. Objectif fonctionnel principal

L'objectif est de construire une boucle d'amélioration SEO continue :

**ANALYSER → AGIR → MESURER → CORRIGER → RECOMMENCER**

À terme, je souhaite pouvoir te donner une instruction aussi simple que :

> Lance un cycle SEO complet pour Vintalyze. Analyse les statistiques Google Search Console, identifie les meilleures opportunités, prépare les améliorations nécessaires et enregistre les résultats.

Tu dois alors être capable de mobiliser les skills, agents, scripts et outils nécessaires sans que je sois obligé de détailler manuellement chacune des étapes.

Tu dois également être capable de reprendre une mission précédente et de comprendre les décisions déjà prises.

Le studio doit constituer une mémoire SEO permanente, indépendante de la mémoire conversationnelle de Devin.

L'objectif n'est pas de multiplier artificiellement les articles ou d'obtenir un score SEO théorique élevé. L'objectif est d'améliorer progressivement la visibilité réelle du site sur Google et de générer du trafic qualifié.

Aucun classement ni délai de progression ne doit être garanti.

## 4. Périmètre initial

Le MVP doit se concentrer sur :

- Référencement naturel Google.
- Google Search Console.
- Analyse des mots-clés.
- Analyse des intentions de recherche.
- Analyse concurrentielle.
- Audits SEO techniques.
- Optimisation des pages existantes.
- Création d'articles SEO.
- Maillage interne.
- Suivi des performances.
- Historique des actions.
- Gestion des missions SEO.
- Amélioration continue.

Ne développe pas pour le moment :

- Gestion des réseaux sociaux.
- Email marketing.
- CRM.
- Publicité payante.
- Automatisation marketing généraliste.
- Facturation ou abonnements du studio.
- Infrastructure SaaS publique.
- Optimisation pour les moteurs de recherche IA comme objectif indépendant.

L'architecture devra néanmoins permettre l'ajout futur de modules marketing indépendants.

## 5. Inspection obligatoire de mon environnement Devin

Avant de commencer le développement, analyse ton environnement d'exécution réel.

Je dispose déjà d'un Starter Pack Devin contenant des skills, des procédures de travail et potentiellement des sous-agents spécialisés.

Tu dois :

1. Localiser ce Starter Pack dans les espaces de travail accessibles.
2. Lire l'intégralité de ses fichiers pertinents.
3. Identifier les skills et agents existants.
4. Comprendre ses règles de fonctionnement.
5. Identifier les mécanismes de vérification, de test, de recherche et de reprise.
6. Déterminer comment ajouter un pack spécialisé SEO sans dégrader le Starter Pack.
7. Réutiliser les mécanismes existants plutôt que les dupliquer.

Ne réécris pas inutilement le Starter Pack.

Si celui-ci est inaccessible, indique précisément ce qui manque et poursuis les travaux indépendants qui restent possibles.

Consulte également la documentation officielle :

https://docs.devin.ai/

Documentation des skills :

https://docs.devin.ai/product-guides/skills

Vérifie notamment :

- Les conventions AGENTS.md.
- La découverte et l'activation des skills.
- Le format SKILL.md.
- Les sous-agents disponibles.
- Les outils MCP.
- Les possibilités d'exécution de scripts.
- Les mécanismes de permissions.
- La gestion des sessions.
- La CLI et les interfaces ACP éventuellement disponibles.
- Les possibilités de reprise et de suivi des missions.

Ne suppose pas que les fonctionnalités de Devin Cloud sont disponibles dans mon éditeur de code local.

## 6. Dépôts GitHub à analyser et à exploiter

Tu dois effectuer une véritable inspection du code source de chaque brique prioritaire avant son intégration.

Ne te contente pas de lire les README.

### 6.1 Claude SEO — Fondation principale

Dépôt :

https://github.com/AgriciDaniel/claude-seo

Claude SEO constitue la fondation fonctionnelle privilégiée du studio.

Analyse et récupère les composants pertinents pour :

- Audit SEO général.
- Audit technique.
- Analyse du contenu.
- Analyse des mots-clés.
- Recherche d'opportunités.
- Analyse concurrentielle.
- Maillage interne.
- Données structurées.
- Stratégie SEO.
- Priorisation des recommandations.
- Intégration Google Search Console.
- Suivi des performances, lorsque réellement disponible.
- Génération de rapports.

Examine les skills, les agents, les scripts Python, les commandes, les extensions et les connecteurs.

Claude SEO étant conçu initialement pour Claude Code, tu dois identifier les incompatibilités avec Devin.

Adapte notamment :

- Les instructions spécifiques à Claude Code.
- Les commandes slash.
- Les références aux outils propres à Claude.
- Les mécanismes de sous-agents.
- Les hooks.
- Les permissions.
- Les chemins des fichiers.
- Les configurations MCP.
- Les scripts d'installation.

Ne considère jamais un skill comme compatible uniquement parce que son fichier SKILL.md peut être lu.

Prouve son fonctionnement par une exécution réelle.

N'installe pas Claude Code comme dépendance obligatoire du studio si ses composants peuvent être portés directement vers Devin.

### 6.2 SEO Machine — Production éditoriale

Dépôt :

https://github.com/TheCraigHewitt/seomachine

Analyse ce projet afin de déterminer ce qu'il apporte en complément de Claude SEO.

Fonctions recherchées :

- Recherche de sujets.
- Analyse des intentions de recherche.
- Recherche concurrentielle.
- Préparation de briefs SEO.
- Construction de plans d'articles.
- Rédaction de contenus.
- Optimisation des titres et métadonnées.
- Contrôle éditorial.
- Maillage interne.
- Vérification de la qualité des contenus.

Ne conserve que les composants qui apportent une réelle valeur supplémentaire.

Adapte les procédures à Devin et au contexte métier de Vintalyze.

Désactive toute publication automatique par défaut, notamment les éventuelles intégrations WordPress.

Si Claude SEO couvre suffisamment ces besoins, évite les doublons.

Claude Blog peut également être étudié comme alternative si nécessaire, après vérification de son dépôt exact.

### 6.3 OpenSEO — Recherche SEO avancée

Dépôt :

https://github.com/every-app/open-seo

Étudie ses capacités concernant :

- Recherche de mots-clés.
- Résultats de recherche Google.
- Analyse concurrentielle.
- Backlinks.
- Outils MCP.
- Recherche de nouvelles opportunités.

OpenSEO repose notamment sur des fournisseurs externes de données SEO, dont DataForSEO.

Ne considère pas ses données comme gratuites simplement parce que le logiciel est open source.

Ne l'intègre que si une lacune de Claude SEO est démontrée et si son coût est acceptable.

Aucune API payante ne doit être activée sans mon autorisation.

### 6.4 LibreCrawl — Audit technique complémentaire

Dépôt :

https://github.com/PhialsBasement/LibreCrawl

Analyse ses capacités concernant :

- Exploration des pages.
- Liens internes.
- Liens cassés.
- Métadonnées.
- Erreurs HTTP.
- Indexabilité.
- Redirections.
- URLs canoniques.
- Structure technique du site.
- Export des résultats.

Vérifie si ses fonctions peuvent être utilisées via une API, des scripts ou un adaptateur, sans devoir intégrer toute son interface.

Ne l'intègre que si les capacités de crawl de Claude SEO sont insuffisantes.

### 6.5 Google Search Console MCP — Solution de secours

Dépôt :

https://github.com/AminForou/mcp-gsc

Ce dépôt doit être étudié comme solution alternative si le connecteur Google Search Console de Claude SEO n'est pas suffisamment portable ou fiable.

Une intégration directe à l'API officielle Google Search Console est également envisageable.

Compare les solutions disponibles selon :

- Simplicité.
- Fiabilité.
- Sécurité.
- Compatibilité Devin.
- Maintenance.
- Authentification.
- Coûts.
- Possibilité d'utilisation indépendante depuis le futur backend.

Retenir une seule solution principale.

Toutes les opérations Google Search Console doivent être limitées à la lecture pour le MVP.

### 6.6 Dépôts complémentaires conditionnels

Les projets suivants ne doivent pas être installés systématiquement.

**SEOMonster**

https://github.com/avansaber/seo-monster

À étudier si nécessaire pour les opportunités SEO, les pages en baisse et l'exploitation des données Search Console.

**CrawlSEO**

https://github.com/crawlseo/crawlseo

À étudier avant de développer le futur dashboard. Vérifier si certains composants peuvent être réutilisés pour éviter de redévelopper une interface existante.

**Marketing Skills**

https://github.com/coreyhaines31/marketingskills

Ne récupérer que les skills SEO réellement utiles et non redondants.

**Lighthouse CI**

https://github.com/GoogleChrome/lighthouse-ci

Option pour les tests techniques et la prévention des régressions.

**SerpBear**

https://github.com/towfiqi/serpbear

Option pour le suivi de positions sur des mots-clés spécifiques. Vérifier les coûts associés aux fournisseurs de données.

**Growth Lab**

https://github.com/tsingyuai/growth-lab

Source d'inspiration architecturale uniquement.

### 6.7 Règles d'exploitation des dépôts

Pour chaque dépôt analysé, documente :

- URL source.
- Branche et commit précis.
- Version.
- Licence.
- Fonctionnalités réellement disponibles.
- Fichiers et composants pertinents.
- Dépendances.
- Interfaces d'intégration.
- Compatibilité avec Devin.
- Coûts éventuels.
- Risques de sécurité.
- Redondances.
- Tests réalisés.
- Décision finale.

Classe les composants selon les statuts suivants :

- Réutilisable directement.
- Adaptation nécessaire.
- Redondant.
- Incompatible.
- Non vérifié.
- Réservé à une phase future.

Conserve les licences, notices et références des composants réutilisés.

Privilégie les adaptateurs et les dépendances épinglées à des versions précises plutôt que la copie intégrale des dépôts.

N'exécute pas aveuglément les scripts d'installation téléchargés depuis Internet.

## 7. Création du Devin SEO Pack

Crée un pack spécialisé nommé :

**Devin SEO Pack**

Ce pack doit compléter mon Starter Pack existant.

Il devra contenir des skills spécialisés issus des meilleures briques analysées.

Exemples de responsabilités à couvrir :

- seo-cycle
- seo-audit
- seo-technical
- seo-keywords
- seo-competitors
- seo-opportunities
- seo-content
- seo-article
- seo-internal-linking
- seo-strategy
- seo-gsc
- seo-monitoring
- seo-report
- seo-verification

Cette liste est indicative.

Ne crée pas artificiellement quatorze skills si les composants existants permettent une organisation plus efficace.

Chaque skill doit préciser :

- Son objectif.
- Ses conditions d'activation.
- Ses entrées.
- Les outils nécessaires.
- Sa procédure.
- Ses sorties.
- Ses critères de vérification.
- Ses conditions d'arrêt.
- Ses restrictions.
- Sa gestion des erreurs.

Les skills doivent être découverts et utilisables dans la version réelle de Devin installée.

Utilise de préférence les conventions officielles, notamment `.agents/skills/`, lorsque leur fonctionnement est confirmé dans l'environnement.

Réutilise les agents existants du Starter Pack pour la recherche, la relecture, les tests et la vérification indépendante.

N'ajoute pas un moteur multi-agents supplémentaire sans nécessité démontrée.

## 8. Création du skill maître seo-cycle

Le skill seo-cycle constitue le cœur du fonctionnement intelligent du Marketing Studio.

Il doit orchestrer automatiquement les étapes suivantes.

### Étape A — Initialisation

- Identifier le projet concerné.
- Charger son contexte métier.
- Charger ses objectifs.
- Charger les données historiques.
- Identifier les missions précédentes.
- Identifier les actions en attente.
- Charger les règles de sécurité.
- Générer un identifiant unique de mission.
- Vérifier les outils et accès nécessaires.

### Étape B — Analyse des performances réelles

Récupérer les données Google Search Console disponibles.

Analyser notamment :

- Clics.
- Impressions.
- CTR.
- Position moyenne.
- Requêtes.
- Pages.
- Pays.
- Appareils.
- Tendances.
- Requêtes en progression.
- Requêtes en baisse.
- Pages en perte de visibilité.
- Requêtes ayant beaucoup d'impressions mais peu de clics.
- Opportunités situées approximativement entre les positions 5 et 20.
- Cannibalisation potentielle entre plusieurs pages.

Comparer des périodes équivalentes et suffisamment complètes.

Ne pas présenter des heuristiques comme des certitudes.

### Étape C — Audit SEO

Exécuter les skills d'audit pertinents.

Analyser les éléments suivants selon les besoins :

- Structure du site.
- Titres.
- Métadonnées.
- Balises HTML.
- Sitemap.
- Robots.txt.
- URLs canoniques.
- Indexabilité.
- Performances.
- Maillage interne.
- Contenus existants.
- Compatibilité mobile.
- Données structurées.
- Erreurs techniques.

Associer chaque constat à une preuve vérifiable.

### Étape D — Recherche concurrentielle

Identifier les véritables concurrents dans les résultats Google pour les requêtes pertinentes.

Analyser, lorsque les données sont disponibles :

- Leur contenu.
- Leurs pages commerciales.
- Leurs articles.
- Leurs angles éditoriaux.
- Les intentions de recherche couvertes.
- Les sujets insuffisamment traités par Vintalyze.

Ne pas inventer les statistiques privées des concurrents.

Ne pas recopier leurs contenus.

Respecter les conditions d'utilisation des sources et les limites de collecte.

### Étape E — Détection des opportunités

Pour chaque opportunité, produire :

- Requête concernée.
- Page concernée.
- Données disponibles.
- Intention de recherche.
- Problème ou opportunité identifiée.
- Action recommandée.
- Impact potentiel.
- Effort estimé.
- Valeur commerciale.
- Niveau de confiance.
- Risques.
- Métrique à surveiller.

Classer les opportunités par priorité.

Privilégier les actions utiles et réalistes plutôt que les optimisations superficielles.

### Étape F — Préparation des actions

Selon les opportunités identifiées, préparer :

- Des modifications de pages existantes.
- Des titres et métadonnées améliorés.
- Des recommandations de maillage interne.
- Des correctifs techniques.
- Des briefs d'articles.
- Des brouillons d'articles SEO.
- De nouvelles pages commerciales si leur nécessité est démontrée.

Ne crée pas un nouvel article si l'amélioration d'une page existante est plus pertinente.

Évite la duplication et la cannibalisation des mots-clés.

Lorsque le dépôt Vintalyze est accessible et que l'autorisation existe, prépare les modifications dans une branche dédiée ou sous forme de diff.

Ne fusionne, ne publie et ne déploie rien sans validation explicite.

### Étape G — Contrôle qualité

Mobilise les skills et sous-agents pertinents afin de vérifier :

- L'exactitude des affirmations.
- La pertinence métier.
- La qualité rédactionnelle.
- L'intention de recherche.
- L'absence de duplication.
- La validité technique.
- Les liens.
- Les risques de régression.
- La conformité aux directives Google.

Interdire les faux témoignages, statistiques inventées et techniques de manipulation abusive.

### Étape H — Enregistrement

Enregistrer durablement :

- La mission.
- Les analyses.
- Les données utilisées.
- Les opportunités.
- Les recommandations.
- Les articles.
- Les modifications proposées.
- Les validations.
- Les refus.
- Les erreurs.
- Les coûts.
- Les prochaines actions.

Distinguer impérativement une action proposée d'une action réellement publiée.

### Étape I — Mesure et amélioration continue

Lors des missions suivantes :

- Charger les actions précédentes.
- Identifier les modifications effectivement mises en ligne.
- Comparer les statistiques avant et après publication.
- Mesurer l'évolution des clics, impressions, CTR et positions moyennes.
- Identifier les améliorations et détériorations.
- Tenir compte de la saisonnalité et du recul disponible.
- Détecter les actions nécessitant une correction.
- Produire de nouvelles recommandations.

Ne pas attribuer automatiquement une évolution à une modification SEO simplement parce que les deux événements se suivent.

## 9. Intégration Google Search Console

Documentation officielle :

https://developers.google.com/webmaster-tools

Référence Search Analytics :

https://developers.google.com/webmaster-tools/v1/searchanalytics/query

Google Search Console doit constituer la source principale pour mesurer la visibilité réelle de Vintalyze dans Google.

Développe un connecteur indépendant de l'interface et, si possible, utilisable sans lancer Devin.

Prévoir :

- Authentification sécurisée.
- Sélection de la propriété.
- Permissions en lecture seule.
- Récupération des statistiques.
- Pagination.
- Gestion des quotas.
- Gestion des erreurs.
- Mise en cache.
- Actualisation manuelle.
- Date de dernière synchronisation.
- Historique des collectes.

Utiliser le scope de lecture seule lorsque applicable :

`https://www.googleapis.com/auth/webmasters.readonly`

Les statistiques doivent pouvoir être consultées sur des périodes de 7, 28 et 90 jours.

Respecte les limitations de GSC :

- Données parfois retardées.
- Requêtes anonymisées ou absentes.
- Résultats potentiellement incomplets.
- Positions moyennes et non positions exactes en temps réel.
- Variations liées aux appareils et aux pays.

Ne calcule pas naïvement une moyenne de plusieurs positions moyennes.

Utilise les agrégations appropriées ou les totaux fournis par Google.

Distingue clairement :

- Une valeur nulle.
- Une donnée absente.
- Une erreur de collecte.
- Une donnée simulée.
- Une donnée réelle.

Aucun identifiant ou token ne doit apparaître dans Git, le frontend, les rapports ou les logs.

Si les accès Google ne sont pas encore disponibles, développe et teste le connecteur avec des fixtures clairement identifiées.

Ne prétends pas avoir validé la connexion réelle tant qu'elle n'a pas été exécutée.

## 10. Architecture technique envisagée

Privilégier une architecture locale simple, modulaire et maintenable.

Technologies proposées :

- Python pour les scripts et le moteur.
- FastAPI pour le futur backend.
- SQLite pour la persistance.
- React et TypeScript pour le futur dashboard.
- Devin SWE pour l'orchestration intelligente.
- MCP, CLI ou API selon les capacités réellement vérifiées.

Ces choix ne sont pas une obligation si les composants existants justifient une meilleure solution.

Structure indicative :

```
marketing-studio/
  README.md
  AGENTS.md
  .agents/
    skills/
      seo-cycle/
        SKILL.md
  skills/
    seo/
  adapters/
    claude_seo/
    gsc/
    content/
  workflows/
  engine/
  clients/
    vintalyze/
  scripts/
  storage/
  reports/
  tests/
    unit/
    integration/
    fixtures/
  docs/
  .env.example
  .gitignore
```

Le dossier dashboard ne devra être développé que pendant la phase dédiée.

Le moteur doit pouvoir fonctionner sans interface graphique.

Adapte cette organisation aux conventions du Starter Pack et à l'environnement constaté.

Prévois des procédures d'installation et de lancement compatibles avec mon environnement Windows.

## 11. Base de données et mémoire permanente

Mettre en place une persistance durable, SQLite étant la solution privilégiée.

Prévoir les entités nécessaires pour stocker :

- Projets.
- Contextes métier.
- Propriétés Google Search Console.
- Mots-clés et requêtes.
- Pages.
- Statistiques historiques.
- Dimensions des statistiques.
- Missions SEO.
- Étapes des missions.
- Audits.
- Problèmes détectés.
- Opportunités.
- Recommandations.
- Articles et versions.
- Modifications techniques.
- Validations.
- Publications.
- Mesures avant et après.
- Rapports.
- Erreurs.
- Coûts éventuels.

Les informations de chaque projet doivent être isolées.

Prévoir :

- Migrations.
- Identifiants uniques.
- Prévention des doublons.
- Historisation.
- Exports JSON et CSV.
- Sauvegardes.
- Reprise après interruption.

Une nouvelle session Devin doit pouvoir récupérer le contexte SEO d'un projet sans avoir accès à la conversation précédente.

## 12. Contrats et exécution des missions

Les différents outils doivent communiquer via des formats structurés et documentés.

Chaque résultat de mission doit préciser au minimum :

- Version du schéma.
- Identifiant du projet.
- Identifiant de mission.
- Étape.
- Statut.
- Date.
- Source des données.
- Caractère réel ou simulé des données.
- Résultats.
- Preuves.
- Erreurs.
- Avertissements.
- Prochaine action.

Prévoir des états de mission explicites :

- En attente.
- En cours.
- Terminée.
- Partiellement terminée.
- En erreur.
- Bloquée.
- En attente de validation.
- Annulée.

Le système doit empêcher qu'une étape en échec soit considérée comme réussie.

La reprise doit éviter de répéter inutilement des appels déjà effectués ou des dépenses déjà engagées.

## 13. Dashboard cible

ATTENTION : cette section décrit le résultat final attendu, pas la première étape de développement.

Ne commence pas à développer le dashboard avant que le moteur SEO, les intégrations et la persistance aient été validés.

Le dashboard devra être accessible localement depuis mon navigateur.

Il devra permettre de sélectionner un projet et de consulter ses informations sans obligatoirement lancer une session Devin.

### Onglet 1 — Vue générale

Afficher :

- Clics Google.
- Impressions.
- CTR.
- Position moyenne.
- Évolution sur 7, 28 et 90 jours.
- Graphiques historiques.
- Comparaison avec la période précédente.
- Dernière synchronisation.
- Dernière mission SEO.
- Opportunités prioritaires.

### Onglet 2 — Mots-clés

Afficher :

- Requêtes Google.
- Pages associées.
- Positions moyennes.
- Impressions.
- Clics.
- CTR.
- Évolution.
- Opportunités.
- Requêtes en progression.
- Requêtes en baisse.

Prévoir la recherche, le tri et les filtres.

### Onglet 3 — Missions SEO

Afficher :

- Missions précédentes.
- Statut.
- Étapes.
- Progression réelle.
- Logs.
- Erreurs.
- Résultats.
- Recommandations.
- Validations nécessaires.

À terme, intégrer un bouton :

**Lancer un cycle SEO**

Ce bouton devra transmettre une instruction prédéfinie à Devin lorsque l'intégration technique aura été validée.

### Onglet 4 — Articles SEO

Afficher :

- Sujets proposés.
- Mots-clés ciblés.
- Briefs.
- Brouillons.
- Articles en relecture.
- Articles validés.
- Articles publiés.
- URLs finales.
- Historique des versions.

Prévoir un workflow de validation humaine.

### Onglet 5 — Historique

Afficher :

- Actions réalisées.
- Modifications proposées.
- Dates de publication.
- Commits et PR.
- Statistiques avant et après.
- Résultats observés.
- Conclusions.
- Actions correctives.

### Connexion entre Devin et le dashboard

J'ai déjà travaillé sur un projet UE-MCP Studio / Devin Edition utilisant notamment des mécanismes ACP, stdio, sessions, prompts et streaming.

Si ce projet est accessible, analyse ses composants pertinents afin de déterminer si certains peuvent être réutilisés.

Ne redéveloppe pas inutilement une couche de communication existante.

Vérifie néanmoins que les interfaces sont réellement compatibles avec l'environnement actuel.

Pour la première version du dashboard, le lancement manuel des missions dans Devin et la lecture de leurs résultats sont acceptables.

L'intégration interactive complète ne devra intervenir qu'après validation de cette première version.

Ne simule jamais une connexion fonctionnelle.

## 14. Plan de développement obligatoire

### PHASE 1 — Audit et portage des composants

Il s'agit de ta première mission effective.

Actions :

- Inspecter mon environnement.
- Inspecter mon Starter Pack.
- Étudier le code des dépôts prioritaires.
- Identifier les composants réellement utiles.
- Identifier les redondances.
- Vérifier les licences.
- Vérifier les dépendances et coûts.
- Tester le portage des skills Claude SEO.
- Tester les scripts nécessaires.
- Évaluer SEO Machine.
- Vérifier les solutions Google Search Console.
- Proposer l'architecture minimale.

Livrables :

- Matrice de compatibilité.
- Rapport d'audit technique.
- Inventaire des composants retenus.
- Inventaire des composants écartés.
- Architecture proposée.
- Premiers composants adaptés.
- Scripts de vérification.
- Résultats des tests.
- Liste des blocages.

Critère de validation :

Les composants indispensables doivent fonctionner réellement dans Devin, ou leurs limitations doivent être précisément identifiées avec une solution alternative.

Aucun dashboard pendant cette phase.

### PHASE 2 — Assemblage du moteur SEO

Actions :

- Créer le Devin SEO Pack.
- Créer le skill maître seo-cycle.
- Mettre en place les adaptateurs.
- Définir les contrats de données.
- Mettre en place les rapports structurés.
- Intégrer le connecteur GSC.
- Mettre en place la journalisation.
- Tester individuellement chaque étape.
- Tester leur enchaînement.

Critère de validation :

Le moteur doit pouvoir exécuter un cycle de test sans dashboard.

Les étapes doivent réellement communiquer entre elles.

Les erreurs doivent être propagées et documentées.

### PHASE 3 — Test de bout en bout sur Vintalyze

Lorsque les accès nécessaires sont disponibles et autorisés :

- Connecter la propriété Google Search Console de Vintalyze.
- Récupérer les statistiques réelles.
- Comparer les résultats à l'interface officielle.
- Exécuter un audit SEO.
- Identifier les opportunités.
- Produire un plan d'action priorisé.
- Préparer au moins une amélioration pertinente.
- Préparer un brief ou un brouillon d'article si nécessaire.
- Exécuter les contrôles qualité.
- Enregistrer les résultats.

Aucune publication automatique.

Tester également :

- L'absence de credentials.
- Les réponses vides.
- Les erreurs API.
- Les quotas.
- L'échec d'un outil.
- L'interruption d'une mission.
- La reprise.
- L'impossibilité de publier sans validation.

Critère de validation :

Une mission réelle doit produire des analyses vérifiables et des actions pertinentes.

Un test effectué avec des données simulées ne valide pas cette phase.

### PHASE 4 — Persistance et suivi

Actions :

- Stabiliser la base SQLite.
- Mettre en place les migrations.
- Enregistrer les missions.
- Enregistrer les statistiques.
- Enregistrer les recommandations.
- Enregistrer les validations.
- Préparer les comparaisons historiques.
- Tester la prévention des doublons.
- Tester la reprise depuis une nouvelle session Devin.
- Tester les exports et sauvegardes.

Critère de validation :

Une nouvelle session doit pouvoir consulter et exploiter les résultats des précédentes missions.

Les comparaisons historiques doivent être reproductibles.

Les mesures après publication nécessitant du recul doivent rester en attente tant que les données ne sont pas disponibles.

### PHASE 5 — Développement du dashboard

Cette phase est interdite tant que les critères indispensables des phases précédentes ne sont pas satisfaits.

Avant de créer l'interface :

- Examiner CrawlSEO et les composants éventuellement réutilisables.
- Vérifier les interfaces du moteur.
- Stabiliser les endpoints.
- Identifier les composants de communication Devin existants.

Développer ensuite :

- Backend local.
- Dashboard React.
- Graphiques.
- Navigation.
- Sélection des projets.
- Historique.
- Mots-clés.
- Missions.
- Articles.
- Gestion des validations.

Dans un second temps, intégrer le lancement de missions Devin depuis le dashboard, lorsque l'interface correspondante est fonctionnelle.

Critère de validation :

Chaque écran et bouton doit correspondre à un fonctionnement réel.

Aucune statistique fictive ne doit être présentée comme une donnée réelle de Vintalyze.

### PHASE 6 — Stabilisation finale

Actions :

- Tests unitaires.
- Tests d'intégration.
- Tests de bout en bout.
- Contrôles de sécurité.
- Vérification de la séparation des projets.
- Vérification des coûts.
- Documentation d'installation.
- Documentation utilisateur.
- Vérification de la reprise des missions.
- Rapport final.

Une planification automatique hebdomadaire pourra être étudiée ultérieurement si le moteur, les interfaces Devin et le budget le permettent.

## 15. Documents de suivi obligatoires

Maintiens une documentation de projet permettant à une nouvelle session Devin de reprendre exactement là où la précédente s'est arrêtée.

Créer notamment, en adaptant les noms aux conventions existantes :

- docs/PROJECT_VISION.md
- docs/ARCHITECTURE.md
- docs/ROADMAP.md
- docs/PROJECT_STATUS.md
- docs/INTEGRATION_MATRIX.md
- docs/TECHNICAL_DECISIONS.md
- docs/UPSTREAM_SOURCES.md
- docs/SECURITY.md
- docs/TEST_REPORT.md
- docs/BLOCKERS.md

Le fichier PROJECT_STATUS.md doit préciser :

- Phase actuelle.
- Fonctionnalités terminées.
- Fonctionnalités réellement testées.
- Fonctionnalités simulées.
- Fonctionnalités non vérifiées.
- Problèmes connus.
- Travaux restants.
- Prochaine étape prioritaire.

Ces documents doivent être actualisés après chaque étape significative.

Ne remplace pas les tests par de la documentation.

## 16. Règles de sécurité et d'autorisation

Tu ne dois jamais :

- Modifier directement la production Vintalyze sans autorisation.
- Déployer automatiquement une modification.
- Fusionner une PR Vintalyze sans validation.
- Publier automatiquement un article.
- Activer une API payante sans accord.
- Stocker des secrets dans Git.
- Afficher des tokens dans les logs.
- Utiliser des données fictives comme données réelles.
- Inventer des résultats de tests.
- Contourner les restrictions des services utilisés.
- Désactiver des protections pour faire fonctionner artificiellement un outil.
- Installer inutilement tous les dépôts étudiés.
- Exposer le dashboard ou la base de données sur Internet par défaut.

Respecter les directives Google Search Essentials :

https://developers.google.com/search/docs/essentials

Le budget additionnel des services externes doit être nul par défaut.

Signale séparément les éventuels coûts d'exécution de Devin et les coûts des fournisseurs de données.

Les contenus générés doivent être exacts, utiles, originaux, cohérents avec Vintalyze et relus.

## 17. Méthodologie de travail

Travaille avec une logique de développement progressive.

Pour chaque fonctionnalité :

1. Comprendre le besoin.
2. Rechercher une solution existante.
3. Inspecter le code source.
4. Vérifier sa compatibilité.
5. Réutiliser ou adapter.
6. Implémenter uniquement ce qui manque.
7. Tester.
8. Corriger.
9. Vérifier indépendamment lorsque possible.
10. Documenter.
11. Effectuer un commit propre lorsque le dépôt est prêt.

Ne développe pas une fonctionnalité complexe si une brique existante et fiable répond déjà au besoin.

Ne me sollicite pas pour des décisions techniques mineures que tu peux résoudre par l'analyse et les tests.

Demande mon autorisation uniquement lorsque cela concerne notamment :

- Des identifiants privés.
- Une dépense.
- Une modification réelle de Vintalyze.
- Une publication.
- Un déploiement.
- Une décision majeure modifiant le périmètre.

Lorsqu'un blocage intervient, poursuis les tâches indépendantes qui restent possibles.

N'annonce jamais une phase comme terminée si ses critères de validation ne sont pas satisfaits.

## 18. Rapport attendu après chaque phase

Présente un rapport contenant :

- Phase concernée.
- Objectif.
- Travaux réalisés.
- Composants réutilisés.
- Sources GitHub et commits.
- Fichiers créés.
- Fichiers modifiés.
- Tests exécutés.
- Commandes reproductibles.
- Résultats observés.
- Fonctionnalités validées.
- Fonctionnalités non vérifiées.
- Blocages.
- Limites.
- Coûts éventuels.
- Décisions techniques.
- Prochaine étape.

Distingue clairement ce qui est documenté, simulé, testé localement et validé en conditions réelles.

## 19. Critère de réussite final

Le Marketing Studio sera considéré comme fonctionnel lorsque je pourrai :

- Ajouter un projet.
- Connecter sa propriété Google Search Console.
- Consulter ses statistiques.
- Demander à Devin de lancer un cycle SEO avec une instruction simple.
- Obtenir des analyses fondées sur des données réelles.
- Identifier des opportunités pertinentes.
- Préparer des améliorations techniques et éditoriales.
- Valider les actions proposées.
- Retrouver l'ensemble des actions dans l'historique.
- Comparer leurs résultats lors des missions suivantes.
- Reprendre le travail depuis une nouvelle session Devin.
- Consulter ces informations depuis le dashboard local.

Le dashboard doit exposer un moteur fonctionnel et non masquer l'absence de moteur.

## 20. Instruction immédiate

Commence maintenant la PHASE 1.

Inspecte l'environnement de travail, localise le Starter Pack, analyse les dépôts GitHub prioritaires, identifie les composants réellement exploitables et commence leur adaptation technique.

Ne te limite pas à me présenter un plan : réalise les travaux techniques de cette première phase et apporte des preuves concrètes.

Ne commence pas le dashboard.

Ne crée pas de fonctionnalités factices.

Ne connecte pas mes comptes privés sans autorisation.

À la fin de cette première phase, présente le rapport complet de compatibilité, les composants effectivement adaptés, les tests réalisés, les blocages éventuels et l'état de préparation pour la phase suivante.

Poursuis ensuite les phases autorisées dont les critères de passage sont satisfaits, sans attendre une validation humaine pour chaque détail technique.

Respecte impérativement les conditions de passage entre les phases.

**La priorité absolue est de construire un moteur SEO réellement fonctionnel, intelligent, réutilisable et capable de s'améliorer au fil des missions.**
