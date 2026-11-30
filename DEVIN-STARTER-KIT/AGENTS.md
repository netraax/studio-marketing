# Consignes de développement — projet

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
