# Découverte de mots-clés — Google Keyword Planner

Portage sélectif de Claude SEO, sans Claude Code. Aucun nouvel écran ou nouvelle
table : les candidats alimentent les Opportunités et la revue existante du plan de travail.
La source Ads et les estimations de marché sont affichées séparément des mesures GSC.
Les candidats ne sont pas scorés selon le CTR et ne produisent aucune action avant
qualification (intention, sources SERP, page existante ou article), puis validation humaine.

## Activation locale Windows

1. Installer la dépendance optionnelle dans la venv existante :
   .venv\Scripts\python.exe -m pip install -r requirements-keyword-discovery.txt
2. Obtenir un accès Google Ads API autorisant Keyword Planning pour un vrai compte client
   (compte manager / jeton développeur et OAuth Google Ads, ou service account autorisé).
   Les accès Search Console seuls ne suffisent pas. Aucune campagne ni dépense n'est lancée.
3. Créer le fichier Google Ads YAML selon la documentation officielle, hors du dépôt,
   par défaut %USERPROFILE%\.config\marketing-studio\google-ads.yaml.
   Si un autre emplacement est choisi, définir MARKETING_STUDIO_ADS_CONFIG.
   Définir MARKETING_STUDIO_ADS_CUSTOMER_ID dans l'environnement de lancement du studio
   (ID du compte client, pas nécessairement celui du manager). Redémarrer le studio.
   Ne jamais transmettre les jetons dans un prompt, rapport, commit ou capture.
4. Vintalyze est configuré avec cinq expressions de départ (France, français).
   Pour les autres projets, ajouter keyword_discovery dans config.json avec enabled,
   seeds, language_id, location_id selon le marché souhaité. Ne jamais supposer un marché.
5. Vérifier la présence des prérequis :
   .venv\Scripts\python.exe -m engine.keyword_discovery status vintalyze
   Le statut disponible ne confirme pas les permissions API. Puis lancer :
   .venv\Scripts\python.exe -m engine.keyword_discovery discover vintalyze
   Le résultat doit être completed avant d'annoncer une collecte réussie.
   Le bouton dans Opportunités effectue la même collecte. Une collecte est bornée à
   100 idées reçues et 10 candidats avec demande disponible; pas de fixture ni de score inventé.
   L'accès absent ou refusé ne bloque pas GSC. Les appels peuvent être soumis à quotas.
6. Vérifier la revue des opportunités, la qualification Devin et la génération manuelle
   d'une recommandation; vérifier que les refus précédents et les données GSC sont préservés.

## Vérifications

Exécuter .venv\Scripts\python.exe -m pytest tests/unit/test_keyword_discovery.py
et les tests existants, puis le build frontend. Sauvegarder la DB locale avant essai.
La table existante est réutilisée; aucune migration spécifique à cette fonctionnalité.
Ne pas fusionner avant contrôle local de Devin. Le SDK et les permissions Ads doivent
être vérifiés sur l'installation réelle. Les volumes sont des estimations historiques
Google Ads (pas de trafic garanti ni mesure de difficulté organique).

Sources:
- https://developers.google.com/google-ads/api/docs/keyword-planning/generate-keyword-ideas
- https://developers.google.com/google-ads/api/docs/client-libs/python/configuration
- https://github.com/AgriciDaniel/claude-seo/blob/5d7d85ef32ade08dd4265cb678af8357ca6e6098/scripts/keyword_planner.py

## Reprise par Devin

Lire [DEVIN_HANDOFF_KEYWORD_PLANNER.md](DEVIN_HANDOFF_KEYWORD_PLANNER.md) avant intégration locale. Les tests Python, le build React et la connexion réelle Google Ads restent à vérifier. Ne pas fusionner avant validation.
