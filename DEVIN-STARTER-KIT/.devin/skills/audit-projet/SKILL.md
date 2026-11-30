---
name: audit-projet
description: Explorer l'architecture, les dépendances, les risques et les tests sans faire de refactoring sauvage.
---

# Audit technique

1. Lire le README, les fichiers manifestes et les points d'entrée.
2. Localiser les chemins de données, interfaces publiques, fonctionnalités déjà présentes et zones fragiles.
3. Examiner versions, licences, sécurité, stockage, authentification, performance et dette technique lorsque pertinent.
4. Relever les commandes de build, lint, tests et le statut Git ; exécuter uniquement les contrôles sûrs, disponibles et non destructifs.
5. Produire un rapport structuré : faits vérifiés (avec chemins), hypothèses, risque/priorité, actions recommandées, preuves et limites.
6. Ne pas modifier le code sauf si l'utilisateur a expressément demandé l'implémentation.

Pour une exploration parallèle, envisager `subagent_explore` si le coût en contexte est justifié.
