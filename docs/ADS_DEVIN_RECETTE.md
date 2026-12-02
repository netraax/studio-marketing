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
