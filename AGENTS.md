# Consignes de développement — Marketing Studio

## Règles permanentes du Starter Kit (conservées)

- Lire l'architecture existante et la demande avant de modifier le code ; ne pas supposer une stack.
- Ne pas écraser de travail local : inspecter `git status` et les différences avant toute modification importante.
- Proposer un plan court avant une tâche complexe ou risquée ; privilégier des étapes vérifiables.
- Réutiliser les modules existants et limiter le périmètre des modifications ; ne pas ajouter de dépendance sans justification.
- Traiter les données, secrets, permissions et commandes destructives avec prudence ; demander accord pour les opérations externes ou irréversibles.
- Écrire ou adapter des tests proportionnés au changement ; exécuter les vérifications disponibles, puis distinguer tests réussis, échoués et non exécutés.
- Ne jamais déclarer « terminé » sans preuve ni inventer un résultat, une configuration ou un test.
- Pour les procédures détaillées, préférer les Skills : `/initialiser-projet`, `/audit-projet`, `/debug-racine`, `/verification-finale`, `/reprise-mission`.
- N'utiliser des sous-agents que pour les tâches réellement séparables ; privilégier `subagent_explore` pour la lecture et éviter plusieurs agents écrivant les mêmes fichiers.
- Ne pas pousser, fusionner, déployer ou publier sans demande explicite.

## Règles spécifiques Marketing Studio / SEO

- Projet multi-sites : ne jamais coder en dur une logique exclusive à Vintalyze ; chaque site client a son contexte isolé dans `clients/<nom>/`.
- Aucune publication, fusion, déploiement ou modification du site Vintalyze sans validation humaine explicite.
- Aucune API payante (DataForSEO, etc.) activée sans autorisation ; budget externe nul par défaut.
- Google Search Console en lecture seule (`webmasters.readonly`) ; aucun token dans Git, les logs, les rapports ou le frontend.
- Distinguer systématiquement données réelles / simulées / fixtures / absentes ; ne jamais présenter une heuristique comme une certitude.
- Ne pas créer d'article si l'amélioration d'une page existante est plus pertinente ; éviter cannibalisation et duplication.
- Le moteur SEO (`engine/`) doit fonctionner sans interface graphique ; le dashboard n'est développé qu'en phase 5.
- Respecter les Google Search Essentials : pas de faux témoignages, statistiques inventées ni techniques manipulatrices.
- Les documents de suivi dans `docs/` (PROJECT_STATUS.md, etc.) sont actualisés après chaque étape significative.
- Windows : utiliser `python` (pas `python3`) ; privilégier des scripts compatibles Windows.

## Demarrage automatique Windows

La cle de registre HKCU\Software\Microsoft\Windows\CurrentVersion\Run\MarketingStudio
lance scripts/studio_launcher.py via pythonw.exe au login Windows : demarre
uvicorn en tache de fond si absent, attend le port 8765, ouvre le dashboard.
Log serveur : storage/uvicorn.log. Pour desactiver : reg delete la cle.
