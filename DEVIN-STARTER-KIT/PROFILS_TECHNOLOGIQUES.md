# Profils de projet — guide d'adaptation (non activé automatiquement)

Ces profils ne sont **pas** des configurations ni des outils installés. Lors de l'initialisation, Devin doit sélectionner seulement les consignes applicables après avoir inspecté le dépôt et les installations réelles.

## Unreal Engine 5
- Vérifier les versions UE, le type de projet (`.uproject`), C++/Blueprint, modules et plugins activés.
- Préserver les assets `.uasset`, références et noms de Blueprints ; ne pas renommer/déplacer massivement.
- Vérifier si l'éditeur Unreal, les outils de build et les MCP Unreal sont réellement accessibles et fonctionnels.
- Demander accord avant toute modification globale d'assets, téléchargement Fab, import massif ou build long.
- Distinguer création de code C++, édition d'assets et modifications nécessitant l'éditeur ouvert.

## Godot
- Vérifier version majeure, `project.godot`, scènes et autoloads.
- Respecter liens ressources/UID et conventions de scènes ; éviter les modifications automatiques des fichiers générés.
- Utiliser l'éditeur et les tests headless seulement si installés, sans présumer que le projet démarre.

## Jeu navigateur / simulation 3D
- Vérifier framework, bundler, TS/JS, gestion d'état, boucle de jeu, assets et sauvegardes.
- Ajouter tests unitaires et tests navigateur selon les scripts existants ; Playwright n'est qu'une option après contrôle des outils déjà présents.
- Séparer logique de gameplay, moteur de rendu et interface ; mesurer le coût des assets et bibliothèques.

## SaaS Python / React / API
- Vérifier backend, frontend, schémas, migrations, stockage, variables d'environnement, auth et CI.
- Ne jamais utiliser une base de production pour des tests, ni effectuer des migrations réelles sans autorisation.
- Exiger tests API, typage, lint et scénarios d'authentification selon les composants disponibles.
- Gérer les secrets hors Git, utiliser des valeurs factices pour les exemples.

## Règle universelle
Une configuration spécialisée vaut mieux qu'un kit surchargé. N'activer que les capacités démontrées nécessaires au projet courant.
