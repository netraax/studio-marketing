# Installation — Marketing Studio

## Prérequis
- Windows 10/11, Python 3.12+, Node.js 20+, Git
- Devin CLI installé (fourni avec Devin Desktop)
- Compte Google Cloud avec service account ajouté à la propriété Search Console (lecture)

## Installation à zéro

```bash
git clone <repo> "stadio marketing"
cd "stadio marketing"
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
cd dashboard/frontend && npm install && npm run build && cd ../..
```

## Credentials Google (hors du dépôt — jamais dans le workspace)

1. Placer la clé JSON du compte de service dans `%USERPROFILE%\.config\claude-seo\service_account.json`
2. Créer `%USERPROFILE%\.config\claude-seo\google-api.json` :
```json
{
  "service_account_path": "C:\Users\<vous>\.config\claude-seo\service_account.json",
  "default_property": "sc-domain:<votre-domaine>"
}
```
3. Ajouter le client_email du service account dans Search Console (utilisateurs, lecture suffit)

## Lancement

```
start-dashboard.bat
```
→ http://127.0.0.1:8765 (API + interface, une seule commande)

## Vérification

```bash
.venv/Scripts/python.exe -m pytest tests/ -v
```
