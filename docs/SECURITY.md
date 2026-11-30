# Sécurité — Marketing Studio

## Vérifié le 2026-12-01 (preuves dans TEST_REPORT.md)

- **0 secret versionné** : clé service account hors du dépôt (`~/.config/claude-seo/`),
  .gitignore protecteur vérifié par `git check-ignore`, scan de patterns (BEGIN PRIVATE KEY,
  sk-*, AIza*) : 0 occurrence dans les fichiers trackés
- **Scope GSC lecture seule** : `webmasters.readonly` exclusif (gsc_query.py ligne 41)
- **CORS restreint** : localhost/127.0.0.1 dev uniquement, méthodes GET+POST seulement
- **SQL paramétré** : toutes les requêtes utilisent des bindings `?` — aucune interpolation
- **Pas d'exécution shell arbitraire** : 0 shell=True / os.system / eval dans le backend
- **Mode bypass interdit** : refusé par l'API (test automatisé)
- **Validation ≠ publication** : l'approbation d'une recommandation ne déclenche aucune
  publication ; les permissions ACP sont granulaires par outil et visibles en direct
- **Aucune API payante** : DataForSEO et équivalents non utilisés
- **Backend local** : écoute 127.0.0.1 uniquement — pas d'exposition réseau

## Points de vigilance documentés

- La clé de service a transité une fois dans une conversation de session — rotation
  recommandée si les conversations sont partagées
- Le mode `accept-edits` autorise Devin à écrire localement après approbation outil par outil —
  surveiller le flux de permissions en direct
- La base SQLite n'est pas chiffrée (usage local mono-utilisateur)
