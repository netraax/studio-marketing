# DEVIN STARTER KIT — édition Windows (23 novembre 2026)

Kit de démarrage pour **Devin Desktop / Devin Local (SWE-2)**. Les fichiers ont été préparés selon la documentation officielle de Devin CLI / Local. Les chemins peuvent évoluer après une mise à jour de Devin.

## Ce qu'il contient

- `AGENTS.md` : petites règles permanentes du projet.
- `.devin/skills/*/SKILL.md` : 5 procédures appelables via `/initialiser-projet`, `/audit-projet`, `/debug-racine`, `/verification-finale`, `/reprise-mission`.
- `.devin/agents/*.md` : 3 sous-agents expérimentaux (chercheur, relecteur, vérificateur de tests).
- `.devin/mcp_config.json` : configuration MCP **vide** et valide, aucune connexion ni clé.
- `PROMPT_PREMIER_DEMARRAGE.md` : premier prompt à coller dans Devin pour qu'il adapte la configuration au dossier.
- `INSTALLER_WINDOWS.ps1` : copie sans écraser les fichiers existants.
- `PROFILS_TECHNOLOGIQUES.md` : indications pour Unreal, Godot, navigateur, SaaS.
- `SOURCES_OFFICIELLES.md` : documentation officielle consultée.

## Méthode A — nouveau projet (la plus simple)

1. Décompresse ce ZIP dans un dossier provisoire.
2. Ouvre ton nouveau projet dans Devin Desktop.
3. Copie **le fichier `AGENTS.md` et le dossier caché `.devin`** de ce kit à la racine du nouveau projet (et non le dossier `DEVIN-STARTER-KIT` tout entier).
4. Ouvre le panneau des agents de Devin, puis **Customize** : regarde si Skills et Subagents sont détectés ; vérifie **Subagents (Preview)** dans les paramètres.
5. Copie le texte de `PROMPT_PREMIER_DEMARRAGE.md` dans la conversation de Devin.
6. Vérifie le rapport de Devin, les scripts et les tests proposés avant toute installation ou connexion externe.

## Méthode B — projet existant avec PowerShell

Depuis le dossier décompressé, dans PowerShell :

```powershell
.\INSTALLER_WINDOWS.ps1 -ProjectPath "D:\chemin\vers\mon-projet" -DryRun
.\INSTALLER_WINDOWS.ps1 -ProjectPath "D:\chemin\vers\mon-projet"
```

Le script **saute les fichiers déjà présents**, ne modifie aucun paramètre global et n'installe aucun paquet. En cas de fichier existant, fais une fusion manuelle après avoir comparé les contenus. Il refuse aussi par précaution une destination inexistante.

## Important

- **Ce kit est un modèle à adapter**, pas un bouton qui garantit l'activation de tous les outils de ton édition/forfait Devin.
- Les sous-agents personnalisés sont expérimentaux ; si un sous-agent n'apparaît pas, vérifier la version de Devin et le panneau Customize.
- Ne pas utiliser de `model:` fixé dans les sous-agents : le routeur de Devin choisira un modèle autorisé par ton compte, sans garantie de coût. Plus de sous-agents = consommation supplémentaire possible.
- Un fichier `.devin/mcp_config.json` contenant `{"mcpServers":{}}` ne connecte **aucun** serveur : c'est volontaire. N'ajoute un MCP qu'après vérification de son utilité, de ses permissions et de son coût.
- Les hooks et plugins ne sont pas activés : ils demandent une revue spécifique au projet, aux commandes disponibles et au système d'exploitation.
- **Ne copie pas automatiquement ce kit dans un projet déjà configuré** sans en inspecter les doublons. Les règles existantes ont priorité sur le modèle générique.
- Un `AGENTS.md` trop long alourdit chaque session ; les longues procédures restent dans les Skills, chargés au besoin.

## Vérification rapide

Demande à Devin : « Liste exactement les règles, Skills, sous-agents et MCP réellement chargés pour ce dossier ; ne confonds pas fichiers présents et fonctionnalités activées. Lance un audit de configuration sans modifier mon code. »

## Mode global (optionnel, à envisager plus tard)

Selon la documentation officielle, `%APPDATA%\devin\AGENTS.md`, `%APPDATA%\devin\skills\` et `%APPDATA%\devin\agents\` s'appliquent à l'utilisateur, pas uniquement au projet. **Ne pas les installer automatiquement** : il est préférable de tester d'abord ce kit dans un dépôt.
