# Prompt à coller dans Devin Desktop lors d'un nouveau projet

Tu es Devin Local / SWE-2 dans le dossier de projet actuellement ouvert. J'ai ajouté un kit de configuration réutilisable ; je veux que tu **l'audites puis l'adaptes** à ce projet, pas que tu recopies aveuglément des règles.

## PHASE 1 — DÉCOUVERTE
- Vérifie la version et le mode d'agent disponibles, l'OS et la racine du projet.
- Inspecte la stack, les dépendances, Git, les fichiers de configuration et les scripts existants.
- Vérifie si `AGENTS.md`, les Skills et les sous-agents sont réellement chargés (pas seulement présents sur disque).
- Identifie les contrôles déjà pris en charge nativement pour éviter les MCP redondants.

## PHASE 2 — ADAPTATION
- Adapte les règles minimales du projet à la stack et aux conventions réelles.
- Conserve les 5 Skills pertinents ; corrige ceux qui ne correspondent pas à la version installée de Devin.
- Vérifie les sous-agents `researcher`, `reviewer`, `test-runner` ; n'en crée pas d'autres sans besoin concret.
- Configure uniquement les contrôles automatiques sûrs liés aux scripts existants ; laisse les hooks actifs désactivés sans validation.
- Propose des MCP selon les besoins (GitHub, navigateur, Unreal, Godot, etc.) **sans les installer ni les authentifier**.
- Prépare une documentation courte pour démarrer, tester et reprendre le travail.

## PHASE 3 — VÉRIFICATION
- Vérifie les chemins et formats pris en charge par cette version.
- Exécute les tests existants non destructifs lorsque c'est possible.
- Compare les fichiers avant/après, respecte le travail non commité.
- N'installe aucune extension ou dépendance sans mon accord ; aucune connexion, secret, push, fusion, publication, suppression ou déploiement sans autorisation.

## RAPPORT
Fournis : état initial, configuration réellement appliquée, fonctionnalités chargées, éléments non vérifiés, commandes/tests exécutés, coûts potentiels et 3 prochains réglages à valider manuellement.

Important : **effectue maintenant les changements locaux sûrs et réversibles**, sans commencer à développer le jeu / l'application tant que je ne te l'ai pas demandé.
