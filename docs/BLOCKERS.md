# Blocages et actions requises

## B1 — Credentials Google absents (BLOQUE PHASE 3)

**Impact** : impossible de récupérer les données réelles Google Search Console, PageSpeed ou CrUX.
Le développement continue avec des fixtures clairement marquées, mais la validation finale
exige une connexion réelle.

**Action requise de l'utilisateur — deux options :**

### Option A — OAuth (recommandée, lecture seule)

1. Créer un projet sur https://console.cloud.google.com/
2. Activer « Google Search Console API » (et « PageSpeed Insights API » pour les CWV)
3. Créer des identifiants OAuth « Application de bureau » (client_secret.json)
4. Exécuter depuis la racine du projet :
   ```
   .venv/Scripts/python.exe adapters/claude_seo/scripts/google_auth.py --auth --creds C:\chemin\client_secret.json
   ```
   Le navigateur s'ouvre pour consentement — scope lecture seule uniquement.
5. Vérifier : `.venv/Scripts/python.exe adapters/claude_seo/scripts/google_auth.py --check`
   → le tier doit passer à 1.

Guide complet : `adapters/claude_seo/references/auth-setup.md`

### Option B — Service account

1. Créer un service account dans Google Cloud, télécharger la clé JSON
2. Ajouter l'email du service account comme utilisateur de la propriété dans Search Console
   (lecture seule suffit)
3. Créer `%USERPROFILE%\.config\claude-seo\google-api.json` :
   ```json
   {"service_account_path": "C:\chemin\service_account.json", "default_property": "sc-domain:vintalyze.fr"}
   ```

**Sécurité** : les credentials vivent dans `~/.config/claude-seo/` — JAMAIS dans le projet/Git.

## B2 — Sous-agents personnalisés non confirmés

Les profils `.devin/agents/researcher.md` etc. n'ont pas démarré en session (copie après démarrage).
**Action** : retester `run_subagent` avec profile `researcher` dans une nouvelle session Devin.
Si l'échec persiste : vérifier le panneau Agents > Customize / Subagents (Preview) dans Devin Desktop.

## B3 — Accès au dépôt Vintalyze (non requis avant phase 3+)

La préparation de modifications réelles du site (branche/diff) nécessitera l'accès au dépôt
Vintalyze. Non nécessaire pour les phases 1-2. Signaler quand pertinent.

## Mise à jour 2026-11-30 (fin de session phase 2)

**BLOCAGE CRITIQUE confirmé** : credentials Google Search Console absents (tier -1).
Conséquence : tout le pilotage quantifié (positions, clics, opportunités réelles,
mesure d'impact) est impossible. Le moteur est prêt et testé en mode fixture —
la connexion réelle est le seul déblocage nécessaire.

Procédure de déblocage (au choix) :
1. **Compte de service** (recommandé, serveur) : créer dans Google Cloud Console,
   activer Search Console API, ajouter l'email du compte de service comme utilisateur
   de la propriété sc-domain:vintalyze.fr (portée lecture suffit), déposer le JSON
   dans ~/.config/claude-seo/credentials/ — voir adapters/claude_seo/auth-setup.md
2. **OAuth** : google_auth.py --setup guidera (navigateur requis)


## RÉSOLU 2026-12-01 : credentials GSC

Le compte de service Google Cloud (projet marketing-studio-516314) est opérationnel.
Clé stockée hors du dépôt dans ~/.config/claude-seo/service_account.json, config google-api.json.
Ne plus jamais placer de fichier credential dans le workspace — .gitignore protège mais
le stockage canonique reste hors dépôt.
