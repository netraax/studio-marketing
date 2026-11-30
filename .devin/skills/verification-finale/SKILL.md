---
name: verification-finale
description: Effectuer une validation indépendante des changements avant de déclarer une mission finie.
---

# Vérification finale

1. Examiner `git status` / `git diff` sans effacer les modifications de l'utilisateur.
2. Vérifier que chaque exigence de la mission a une preuve d'implémentation ou une limitation déclarée.
3. Détecter les erreurs de compilation, typage, lint, tests, sécurité et compatibilité selon la stack effectivement installée.
4. Exécuter les vérifications sûres et disponibles ; ne pas installer de nouveaux outils sans nécessité.
5. Si une seconde analyse est utile, solliciter le sous-agent `reviewer` sans transformer son rapport en preuve de tests.
6. Résumer dans un tableau : commande / résultat (OK, échec, non exécutée) / notes.
7. Ne déclarer « terminé » que si le périmètre demandé et les critères d'acceptation sont satisfaits.

Une absence de tests n'est pas un succès. Ne pas pousser, déployer ou fusionner sans autorisation.
