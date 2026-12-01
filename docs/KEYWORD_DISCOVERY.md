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

Exécuter .venv\Scripts\python.exe -m pytest tests/unit/test_keyword_discovery.py -q,
puis .venv\Scripts\python.exe -m pytest tests/unit -q sur une copie de la base.
Exécuter ensuite npm ci, npm run lint et npm run build dans dashboard/frontend.
Sauvegarder la DB locale avant essai et ne jamais utiliser la base active comme base de test.

Pour un test navigateur isolé sans toucher au studio qui tourne sur le port 8765,
lancer le backend de la copie sur un autre port (par exemple 8766), puis dans
dashboard/frontend en PowerShell :
$env:VITE_API_BASE="http://127.0.0.1:8766"; npm run dev -- --host 127.0.0.1 --port 5173
La valeur par défaut du frontend reste http://127.0.0.1:8765.

La table existante est réutilisée; aucune migration spécifique à cette fonctionnalité.
Ne pas fusionner avant contrôle local de Devin. Le SDK et les permissions Ads doivent
être vérifiés sur l'installation réelle. Les volumes sont des estimations historiques
Google Ads (pas de trafic garanti ni mesure de difficulté organique).

Sources:
- https://developers.google.com/google-ads/api/docs/keyword-planning/generate-keyword-ideas
- https://developers.google.com/google-ads/api/docs/client-libs/python/configuration
- https://github.com/AgriciDaniel/claude-seo/blob/5d7d85ef32ade08dd4265cb678af8357ca6e6098/scripts/keyword_planner.py

## Reprise par Devin

Lire [DEVIN_HANDOFF_KEYWORD_PLANNER.md](DEVIN_HANDOFF_KEYWORD_PLANNER.md) avant intégration locale. Depuis le 2026-12-01, les tests hors connexion, le build React et un parcours navigateur sur copie ont été vérifiés par Devin; la connexion réelle Google Ads reste non vérifiée. Ne pas fusionner avant validation humaine explicite.
