---
name: debug-racine
description: Diagnostiquer un bug reproductible, trouver la cause et corriger avec tests de non-régression.
---

# Débogage reproductible

1. Reformuler le symptôme, les étapes de reproduction, le comportement attendu et les environnements concernés.
2. Lire les logs et repérer le flux de code pertinent ; inspecter les modifications Git avant toute écriture.
3. Proposer 2 ou 3 hypothèses classées et choisir des vérifications minimales pour les départager.
4. Reproduire le bug si possible ; sinon décrire la limite avec précision.
5. Appliquer la correction la plus localisée, ajouter un test de non-régression pertinent si possible.
6. Lancer tests ciblés puis vérifications transversales proportionnées au risque ; ne pas masquer les erreurs existantes.
7. Rendre un bilan : cause identifiée ou probable, fichiers modifiés, preuves, tests, problèmes non résolus.

Ne pas lancer de migration destructive ou modifier des données réelles sans autorisation.
