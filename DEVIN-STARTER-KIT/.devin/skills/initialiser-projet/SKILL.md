---
name: initialiser-projet
description: Auditer un projet nouveau ou existant et adapter prudemment l'environnement de travail Devin.
---

# Initialisation du projet

1. Identifier la racine du dépôt, l'OS, la stack, les gestionnaires de paquets, les scripts de test et les dossiers critiques ; décrire les inconnues.
2. Exécuter `git status` si Git est disponible. Relever tous les fichiers de règles, Skills, agents, hooks, MCP et configurations existants.
3. Construire une carte simple du projet : principales entrées, architecture, dépendances, démarrage, tests et limites.
4. Comparer cette carte au `AGENTS.md` et aux Skills : corriger uniquement les règles pertinentes ; éviter les doublons et les consignes inutiles.
5. Préparer, **sans les installer ni activer sans accord**, les outils externes, permissions supplémentaires, hooks et MCP adaptés au projet.
6. Vérifier la découverte réelle des Skills et agents via les outils / UI disponibles. Le fait qu'un fichier soit présent ne suffit pas pour affirmer qu'il est chargé.
7. Retourner un tableau : élément, état initial, changements locaux, validations, étapes manuelles, coûts/risques.

Contraintes : ne jamais écraser une configuration existante, lancer de commandes destructives, publier sur GitHub ou modifier l'environnement global sans accord. Pour les nouveaux projets vides, proposer d'abord une stack et attendre la demande explicite de créer l'application.
