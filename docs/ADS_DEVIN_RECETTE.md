# Passation Devin — Google Ads : recette locale avant mise en service

Date : 2026-12-02. Branche : `fix/ads-safe-campaign-creation`.
PR : https://github.com/netraax/studio-marketing/pull/4 (brouillon, non fusionnée).

## Mission

Terminer la recette sur le PC Windows du propriétaire, sans reconstruire Marketing Studio ni refaire les identifiants déjà fonctionnels en lecture. Objectif : Devin accompagne la préparation d'une campagne Google Search Vintalyze, le propriétaire relit, confirme la création en pause, puis confirme distinctement son activation ou sa suspension depuis le dashboard. Aucun test ne doit entraîner de dépense réelle.

## État livré sur la branche

- Requête de création groupée, `partial_failure=False`, validation Google préalable, pas de nouvelle tentative automatique sans les indicateurs de sécurité.
- Budget, dates, ciblage, mots-clés et RSA transmis ; vérification de devise.
- Réservation SQLite avant création et conservation du résultat distant ; un résultat incertain bloque la répétition.
- Boutons Vérifier avec Google / Créer en pause / Activer la campagne / Mettre en pause dans Publicité > Brouillons.
- Confirmation propriétaire séparée par jeton ; version et digest contrôlés pour la création et l'activation.
- La campagne est créée PAUSED, ses groupes, mots-clés et annonces sont ENABLED mais ne peuvent pas diffuser sous le parent en pause. Ce choix évite une activation de campagne sans annonces éligibles. L'approbation éditoriale Google reste indépendante.
- L'activation utilise uniquement le champ status de la campagne distante liée au brouillon ; lecture préalable, vérification du budget réel, de la devise, du nom, des dates et de la version, validation de la mutation, puis relecture du statut. La pause reste accessible pour un identifiant distant connu même si le brouillon a changé.
- 17 nouveaux cas pytest de création, autorité et réservation ont été ajoutés. Sept premiers cas et cinq assertions du jeton ont été contrôlés sur des reproductions isolées ; la suite réelle, le build et les nouvelles commandes de statut n'ont pas été exécutés dans cet environnement. Aucun résultat CI complet constaté. Ne pas présenter ces fonctionnalités comme validées en production.

## 1. Reprendre sans perdre le travail local

- Vérifier git status, git remote -v, branche actuelle et changements non commités. Ne pas écraser les modifications locales. Sauvegarder la base SQLite et les configurations hors dépôt ; ne jamais copier les secrets dans GitHub.
- Récupérer la branche avec git fetch origin, puis utiliser un worktree ou une branche locale dédiée à origin/fix/ads-safe-campaign-creation. Comparer à main et relire la PR. Ne pas fusionner avant recette.
- Utiliser l'environnement Python et les dépendances existantes. Vérifier la version exacte de google-ads, les champs protobuf, les types et les méthodes installés, sans afficher les fichiers de credentials.
- Garder le backend sur 127.0.0.1 ; aucun accès réseau distant au dashboard.

## 2. Tests hors réseau (obligatoires avant permissions réelles)

Depuis la racine, avec l'environnement Python du Studio :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/test_ads_mutation_safety.py tests/unit/test_ads_atomic_creation.py tests/unit/test_ads_owner.py tests/unit/test_ads_v1_workflow.py -q
.\.venv\Scripts\python.exe -m pytest -q
Set-Location dashboard/frontend
npm ci
npm run build
npm run lint
```

Adapter le chemin de l'environnement et l'installation npm au lockfile réel ; relever les erreurs existantes séparément des régressions. S'assurer que la suite complète est hors réseau avant exécution ; isoler les tests marqués live. Ajouter des tests mock SDK pour engine/ads/campaign_status.py et sa route, puis lancer les tests. Ne pas utiliser le compte facturable pour les tests automatiques.

Matrice d'acceptation :

| Cas | Résultat attendu |
|---|---|
| Lecture seule / jeton absent ou erroné | Pas d'écriture, refus explicite |
| Brouillon modifié après confirmation | Création et activation bloquées |
| Échec validate_only, TypeError, timeout avant envoi | Pas de mutation réelle |
| Deux créations simultanées / timeout après envoi | Au plus une tentative réelle, réservation conservée |
| Création atomique | Budget, campagne, ciblage, groupes, mots-clés et RSA cohérents ; parent PAUSED, enfants ENABLED |
| Date ISO, dates avec heures, fin absente | Compatibilité exacte avec SDK installé ; aucune date implicite non comprise |
| Enchères manual_cpc, maximize_clicks, maximize_conversions | Champs et oneof SDK conformes, stratégie correcte |
| Activation : version et digest valides, budget et devise identiques | Une validation puis mise à jour du seul champ status, relecture du statut ENABLED |
| Activation : budget distant modifié / partagé / hors plafond, compte différent, date modifiée | Bloquée avant écriture |
| Activation : brouillon non relu, identifiant inconnu, état incertain | Bloquée avant écriture |
| Pause : campagne liée, même si brouillon modifié | PAUSED confirmé, aucun changement de budget |
| Timeout ou relecture échouée après changement de statut | État incertain visible, pas de retry automatique ; pause manuelle possible |
| Redémarrage / changement de projet / clics rapides | Pas de doublon, pas de secret conservé dans l'interface, aucun état d'un autre projet |
| Interface | Boutons et confirmations explicites, erreurs lisibles, statut affiché comme dernier état confirmé |
| SEO, GSC, Keyword Planner, statistiques | Aucune régression de lecture |

Tester particulièrement la concurrence, le crash après écriture distante et avant commit local, le rapprochement des ressources existantes et les migrations SQLite sur une copie. Une réservation incertaine ne doit jamais être effacée automatiquement. Vérifier que le budget est une moyenne journalière Google Ads, pas un plafond strict de dépenses par jour ; contrôler aussi le risque cumulé des campagnes actives.

## 3. Recette Google sans dépenses

1. Réutiliser les identifiants hors dépôt. Vérifier compte sélectionné, devise, fuseau, droits Google Ads, niveau du jeton développeur et compatibilité API. Distinguer la politique locale ads_write_policy des permissions réelles Google.
2. Utiliser d'abord un compte Google Ads de test non facturable, avec sa configuration de test et une base locale isolée. Ne pas modifier les autorisations du compte Vintalyze de production pour faire des tests.
3. Créer un brouillon de test avec nom unique, dates futures explicites et budget faible. Vérifier l'ensemble des paramètres, la simulation, création en pause, les IDs distants, le statut parent et enfants.
4. Sur ce compte de test uniquement, cliquer Activer puis Mettre en pause, vérifier les états réels sur Google et les journaux. Tester les cas négatifs sans modifier le compte de production.
5. Vérifier la chaîne Devin : demande en français -> recherche Keyword Planner réelle -> recommandations argumentées -> brouillon sauvegardé -> relecture humaine -> création en pause -> activation distincte. Devin ne doit jamais saisir le jeton propriétaire ni déclencher la diffusion à la place du propriétaire. Vérifier la visibilité du budget, des dates et du suivi de conversions. Les estimations ne sont pas des garanties.
6. Rapporter les résultats et les écarts. Si un compte de test est indisponible, conserver l'écriture de production désactivée et indiquer le blocage. Ne pas remplacer un test par une publicité facturable.

## 4. Autorisation de mise en service (propriétaire seulement, après recette)

- Vérifier d'abord les permissions déjà en place ; si nécessaire le propriétaire accorde le rôle Google Ads approprié à son identité existante, sans créer de nouvelle clé inutile.
- Configurer un jeton propriétaire aléatoire de haute entropie, 32 à 256 caractères, conservé hors dépôt et hors conversation. Le backend reçoit uniquement son empreinte SHA-256 hexadécimale dans `MARKETING_STUDIO_ADS_OWNER_TOKEN_SHA256`. Le propriétaire saisit le jeton dans le champ masqué lors des opérations.
- Ce jeton protège l'API du dashboard ; il ne constitue pas une séparation de sécurité contre un agent ayant accès aux secrets, au processus, à SQLite ou au système de fichiers. Avant toute autorisation, vérifier les permissions réelles de Devin et conserver les identifiants d'écriture hors de son accès direct. Si cette séparation ne peut pas être garantie, laisser l'écriture bloquée.
- Utiliser le mécanisme de provisionnement propriétaire existant ou documenter une procédure locale contrôlée, avec journalisation, avant de lever ads_write_policy.write_enabled. Ne jamais ajouter un déverrouillage automatique ni un endpoint de modification libre de la politique.
- Vérifier les paramètres distants dans Google Ads avant activation (le contrôle automatique de budget/date/nom ne détecte pas tous les changements externes de ciblage ou d'annonces). Ne pas activer une campagne réelle sans autorisation distincte du propriétaire ; ne pas élargir le budget ni créer une promotion automatiquement.
- Si un statut devient incertain, vérifier immédiatement le compte Google Ads ; mettre en pause manuellement si nécessaire. Les dépenses déjà engagées peuvent apparaître après la pause. Garder une procédure de pause directe sur Google Ads même si le Studio est arrêté.

## 5. Livrable attendu de Devin

Compte rendu daté avec SHA testé, versions, commandes exactes, nombre de tests réussis/échoués/ignorés, preuves expurgées, captures de l'interface, résultats du compte test, écarts et correctifs. Indiquer séparément : code prêt, tests locaux réussis, test distant non facturable réussi, décision propriétaire de mise en service. Garder PR en brouillon jusqu'à validation. Ne fusionner ou activer rien sans accord explicite. Aucun secret dans les rapports.

Références officielles : https://developers.google.com/google-ads/api/samples/update-campaign ; https://developers.google.com/google-ads/api/docs/campaigns/budgets/overview ; https://developers.google.com/google-ads/api/docs/campaigns/create-campaigns .

## 6. Évolution validée par le propriétaire — copilote simple et analyse de campagne

Statut au 2 décembre 2026 : **première implémentation enregistrée sur la branche, recette locale à effectuer**. À traiter sans retarder la recette de la création/activation actuelle. Réutiliser les modules existants ; pas de chatbot, nouveau fournisseur IA, système multi-agents ou infrastructure supplémentaire.

### Lot A — analyser la campagne sélectionnée

- Dans Publicité > Performance, ajouter « Analyser cette campagne » ; utiliser la campagne et la période sélectionnées, en cours ou terminée. Sans sélection, nommer explicitement l'analyse globale.
- Réutiliser `engine/ads/performance.py` et `engine/ads/insights.py`. Les routes GET ads/analysis et POST ads/analysis/recommendations doivent recevoir le même campaign_id et la même période que la vue Performance. Ne pas mélanger les comptes ni attribuer des revenus business globaux à une campagne particulière.
- Présenter un bilan court : résultats constatés, points forts, points à améliorer, jusqu'à trois actions justifiées. Utiliser impressions, clics, CTR, coût, CPC, conversions, CPA et ROAS lorsque interprétables. Comparer uniquement des périodes/campagnes comparables. Afficher les dates, la dernière synchronisation et les limites de mesure ; pas de seuil universel ni de causalité inventée.
- Conserver les conclusions utiles via le système de recommandations existant, avec identifiant de campagne, compte, période, date et preuves. Déduplication par périmètre ; ne pas écraser les enseignements d'une autre campagne. Distinguer « pas encore de données » de zéro observé.
- Ne pas prétendre analyser les performances par mot-clé ou annonce : la collecte actuelle est par jour/campagne. Si ce niveau de détail est indispensable, documenter la collecte lecture seule manquante séparément ; ne pas inventer les gagnants.

### Lot B — enrichir les six étapes du formulaire existant

Ajouter un encadré « Conseils du copilote » dans AdsPreview.jsx / AdsPreviewPanels.jsx. Afficher au plus quelques conseils pertinents, une justification courte, les sources et un bouton « Appliquer la suggestion » uniquement lorsqu'une modification locale du brouillon est valide.

1. Objectif : expliquer inscription vs abonnement payant selon la mesure disponible ; proposer un marché uniquement sur preuves compatibles.
2. Mots-clés : réutiliser Search Console et Keyword Planner, classer les pistes selon pertinence commerciale, volumes, concurrence et enchères ; différencier impressions SEO et volume de recherche. Filtrer les métriques Planner par pays/langue sélectionnés (l'estimation actuelle indexe uniquement par mot-clé) et indiquer les données manquantes.
3. Budget : partir du budget choisi par le propriétaire, des CPC mesurés compatibles ou des proxies Planner explicitement identifiés. Montrer une fourchette de clics et dépense indicative sur la durée ; aucune promesse de résultat ni augmentation automatique. Ne pas appeler le budget quotidien moyen Google un plafond absolu.
4. Annonce : suggérer quelques titres/descriptions à partir du contexte projet et des mots-clés, sans allégations commerciales non vérifiées. Vérifier les longueurs et la destination. Réutiliser les skills Devin existants si nécessaire, sans discussion interactive imposée.
5. Mesure : signaler tracking absent/non vérifié, différencier inscriptions et abonnements. Expliquer la stratégie d'enchères ; ne proposer une valeur applicable que si le formulaire, le contrat et le SDK la supportent réellement. Corriger le CPC manuel nul avant toute création réelle.
6. Relecture : vérifier cohérence budget/dates/ciblage/textes et afficher les enseignements des campagnes précédentes pertinents au même projet/compte/objectif/marché. Ne pas modifier le brouillon sans clic explicite.

### Recette complémentaire

- Deux campagnes de test aux résultats différents : sélectionner A puis B, vérifier les métriques, conclusions et recommandations persistées distinctes ; changer la période et le projet, vérifier l'absence de résultat obsolète.
- Campagne sans diffusion, sans conversion, données récentes ou attribution non vérifiée : conseils prudents, aucune statistique inventée ni conclusion de rentabilité infondée.
- Deux marchés avec le même mot-clé et enchères différentes : les conseils et estimations utilisent le marché choisi.
- Créer un nouveau brouillon : les enseignements pertinents apparaissent dans les étapes, sans imposer les choix précédents. Sans historique, assistance fondée sur les seules données disponibles.
- Appliquer une suggestion locale, enregistrer et relire une nouvelle version ; aucune écriture distante déclenchée. Vérifier la régression des tests, le build frontend et le parcours Windows avant intégration.

Critère final : créer → diffuser sous contrôle propriétaire → mesurer → analyser → améliorer le prochain brouillon, dans les écrans actuels et sans complexité supplémentaire. Les fonctionnalités d'analyse et de conseil ne nécessitent pas d'écriture Google Ads.


### État de livraison complémentaire

- Implémenté : filtrage campagne/période sur les deux routes d'analyse, bilan et bouton dans Performance, conservation locale des conseils avec leur périmètre, restitution des enseignements dans l'assistant. Le bouton de conservation est volontairement explicite.
- Implémenté : panneau de conseils contextuels pour les six étapes, choix de marché pour Keyword Planner et estimation, ajout de mots-clés et exemples de textes Vintalyze, choix d'enchères et CPC manuel explicite. Les textes sont des modèles fondés sur le contexte projet, pas une génération IA dynamique ; le classement des mots-clés est une heuristique volume et présence SEO, pas une mesure de l'intention d'achat. Les enseignements sont filtrés par compte/projet, pas par objectif ou marché de l'ancienne campagne (ces dimensions ne sont pas disponibles dans les statistiques de campagne actuelles).
- Trois nouveaux tests Python ajoutés dans test_ads_v1_workflow.py : séparation des recommandations de deux campagnes, absence de données, marché Keyword Planner. **Non exécutés ici**. Vérifier notamment la sérialisation et relecture des preuves, l'absence de fusion inter-campagnes, le changement de projet/période, les stratégies d'enchères SDK, le build JSX et les montants en micros.
- Ne pas considérer les conseils comme des recommandations d'investissement automatiques ; le budget et le lancement restent décidés par le propriétaire. Aucune campagne réelle ni dépense.
- Restant : recette complète, amélioration du classement commercial si nécessaire, preuve de compatibilité objectif/marché des leçons si de nouvelles données sont ajoutées, détail par mot-clé/annonce uniquement si demandé. Ne pas ajouter de chatbot ou de nouveaux services pour cette V1.


## Recette complémentaire : reprise des missions Devin après interruption
- Sur Windows, lancer une mise en œuvre SEO isolée puis interrompre le serveur pendant une modification. Relancer : la tentative est interrompue, le journal affiche les dernières traces disponibles, le plan et Validations proposent la reprise.
- Refaire avec une correction demandée par l'utilisateur : vérifier que la révision sort de « correction en cours », que les observations originales sont réutilisées et que la reprise ne crée pas un autre worktree.
- Comparer branche, git status et diff avant/après reprise. Ne jamais reset, commit, push, fusion ou publier sans validation humaine. Vérifier qu'un double clic ne lance pas deux tentatives et que la reprise échoue clairement si le worktree manque.
- Vérifier que le plan pointe vers la nouvelle tentative et invalide les preuves de l'ancien diff/commit. Tester une reprise réussie puis la relecture humaine.
- Limites : nouvelle session ACP contextualisée, pas de restauration de la mémoire interne de l'ancienne session. Les missions libres sans mise en œuvre liée ne sont pas relancées automatiquement. Les anciens journaux peuvent être incomplets ; les nouveaux sont sauvegardés périodiquement.
- Tests Windows/intégration à exécuter par Devin avant validation de la PR.


## Recette complémentaire — navigation et plan marketing

Les changements de cette section sont sur la branche de travail, non fusionnés. Aucun test de bout en bout Windows n'a été exécuté depuis GitHub.

1. Reconstruire le frontend avec les scripts habituels du dépôt, démarrer le backend local et vérifier que l'ouverture du Studio affiche Aujourd'hui.
2. Vérifier les cinq espaces (Aujourd'hui, SEO, Publicité, Articles, Devin), leurs sous-pages, l'aide et les paramètres. Les douze routes précédentes restent disponibles. Tester les liens contextuels des missions, le focus sur les cartes et le retour au plan.
3. Sur une mission guidée avec action utilisateur, vérifier le point d'exclamation orange sur le groupe et la sous-page cible ; une mission Devin en cours affiche un point bleu, une permission en attente affiche un point orange dans Devin. Vérifier le changement d'état et l'absence de fuite entre projets.
4. Tester Aujourd'hui avec plusieurs missions, en attente, terminées et reportées. Vérifier que les données et preuves existantes sont conservées.
5. Cliquer sur Actualiser mon plan marketing : un cycle SEO en mode plan et une collecte Ads en lecture seule sont demandés. Vérifier que l'API remonte les erreurs Ads même si le HTTP est 200 ; aucun message de réussite si status != completed. Un double clic / deux demandes concurrentes de cycle pour le même projet ne doivent pas lancer deux sessions. Ne pas activer ni créer de campagne.
6. Suivre le run ouvert via le bouton de suivi : conversation, traces de réflexion transmises, autorisations, erreurs, historique et détails techniques doivent rester accessibles. Vérifier également les réglages avancés (modèle, permissions, niveau de réflexion) et les liens vers Validations pour reprendre un travail interrompu.
7. Vérifier que le plan se recalcule après la persistance des recommandations du cycle, que les missions existantes ne sont pas dupliquées et que le cycle utilise --no-fixture. Vérifier sur un historique réel que les actions déjà publiées sans recul suffisant restent en attente de mesure ; ne pas conclure à un impact sans preuve.
8. Vérifier que la collecte Ads n'est pas présentée comme une analyse automatique de chaque campagne : les recommandations Ads peuvent encore être lancées depuis leur écran dédié. Le suivi des validations hors mission active et l'unification complète des deux vues historiques Devin restent des points à évaluer en recette.


## Recette complémentaire — guide marketing intelligent et collecte GSC directe

### Comportement attendu
- Depuis Aujourd'hui → Résultats, le bouton Actualiser Google Search Console appelle le connecteur réel en lecture seule, sans Devin. Collecte journalière sur 90 jours et requête/page sur 28 jours ; dates retournées par Google, révisions des valeurs sans doublon, états partiels/erreurs explicites. Les séries jour/requête et jour/page historiques ne sont pas encore rafraîchies par ce bouton.
- Les règles du plan utilisent uniquement les données GSC et Ads réelles enregistrées. Les seuils sont des heuristiques à évaluer sur Vintalyze, pas des standards universels : données GSC âgées de plus de 7 jours, baisse de clics d'au moins 30 % sur deux fenêtres complètes de 14 jours avec au moins 20 clics antérieurs, moins de 500 impressions requête/page pour suggérer une exploration, positions 4–20 avec au moins 20 impressions pour les opportunités, délai de 28 jours avant analyse d'impact, et au moins 20 clics avec dépense et zéro conversion rapportée sur une fenêtre Ads J-30 à J-7.
- Une analyse ciblée SEO au plus à chaque génération, en complément du cycle existant, avec temporisation et historique. La mission Ads renvoie vers l'analyse réelle du module Publicité, sans conclure à une perte ou déclencher une mutation.
- Dans le parcours guidé, le type Devin est présélectionné. Le lancement explicite lie le run à la mission, puis le suivi et la relecture humaine restent nécessaires. Un arrêt de run ne prouve pas la qualité d'un rapport. Les recommandations produites par Devin doivent toujours passer les validations existantes.

### Vérifications locales à effectuer
1. Exécuter `.venv/Scripts/python.exe -m pytest tests/unit/test_guided_marketing.py` puis la suite de tests existante ; reconstruire le frontend.
2. Tester le bouton GSC sans credentials, avec réponse Google en erreur JSON, avec données réelles, puis une seconde collecte de même fenêtre ; vérifier les dates, l'absence de doublons et les valeurs mises à jour. Vérifier que les graphiques ne répètent pas une date.
3. Tester les seuils sur une copie de la base de Vintalyze et vérifier que les fixtures ne déclenchent aucune analyse business. Vérifier la priorité, l'absence de missions répétées et la non-génération de tâches artificielles.
4. Tester la navigation guidée vers Devin, la présélection exacte, le lancement unique, l'identifiant lié, l'état en cours / permission / bloqué, la reprise sous forme de nouveau run et la relecture humaine. Vérifier la production de livrables et l'enregistrement des recommandations si le skill le prévoit.
5. Tester la découverte de mots-clés avec/sans accès Keyword Planner ; la mission doit indiquer les limites. Vérifier que les résultats d'impact ne sont pas présentés comme causaux.
6. Contrôler que les actions publicitaires sont seulement analytiques et qu'aucune campagne n'est créée/activée.
7. Vérifier les permissions du mode plan et du mode accept-edits local existant pour le recalcul d'opportunités. Aucun lancement réel, test Windows ou validation de résultat GSC n'a été effectué depuis cette intervention GitHub.
