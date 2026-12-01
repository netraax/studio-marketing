# Gate 1 Ads — isolation Windows par `studio-ads-worker` (abandonné)

**Statut au 2026-12-01 : chantier abandonné par décision propriétaire. L'isolation fichiers/identité avait été prouvée dynamiquement, mais le gate complet n'a jamais été validé car le loopback restait accessible.**
**Ce document est conservé comme archive/preuve et comme base de restauration ciblée. Il ne décrit plus une exigence du module Google Ads.**

Le module Ads actuel utilise directement l'API officielle Google Ads depuis le backend existant, avec sécurité applicative raisonnable. Les scripts `scripts/ads_isolation/` ne sont plus une dépendance du runtime Ads et ne doivent pas bloquer son développement.

## Restauration ciblée des modifications Windows — à préparer puis valider, ne pas exécuter automatiquement

Principes obligatoires :

- sauvegarder d'abord les ACL/droits/règles concernés et l'état `C:\ProgramData\studio-ads\install-state.json` ;
- supprimer uniquement les objets explicitement créés pour `studio-ads-worker` ;
- ne jamais réinitialiser globalement les ACL du profil ou du dépôt ;
- traiter séparément : tâche planifiée, règle pare-feu, droits de logon, ACE deny du worker, compte local, répertoire `C:\ProgramData\studio-ads` ;
- produire une liste sèche avant exécution et demander validation humaine ;
- conserver les sauvegardes `secedit` déjà écrites sous `C:\ProgramData\studio-ads\security-backup\`.

Éléments connus à traiter lors de cette procédure : tâche `MarketingStudioAdsIsolationProbe`, règle `MarketingStudio-AdsWorker-BlockOutbound`, compte local `studio-ads-worker` (SID `S-1-5-21-1303655445-3765686152-3393091565-1005`), ACE deny portant ce SID sur profil/dépôt/secrets/navigateurs, droits `SeBatchLogonRight`, `SeDenyInteractiveLogonRight`, `SeDenyNetworkLogonRight`, puis répertoire d'échange. La propagation accidentelle dans des parties du profil doit être auditée par ciblage du SID worker, jamais par réinitialisation large.

## Architecture mise en place par les scripts

- Compte local dédié `studio-ads-worker`, non administrateur.
- Tâche planifiée `MarketingStudioAdsIsolationProbe` en logon **S4U** :
  - aucun mot de passe n'est stocké par le Planificateur ;
  - le mot de passe initial du compte est généré aléatoirement en mémoire pendant l'installation, jamais affiché et jamais écrit ; Windows exige ce mot de passe une fois en mémoire pour autoriser l'enregistrement S4U, puis il n'est pas stocké par le Planificateur ;
  - la tâche n'a aucun déclencheur horaire ; elle est lancée explicitement à la demande.
- Droits de logon : `SeBatchLogonRight` est ajouté pour permettre la tâche ; `SeDenyInteractiveLogonRight` et `SeDenyNetworkLogonRight` sont ajoutés pour interdire la session interactive et le logon réseau. Une sauvegarde `secedit` est écrite sous `C:\ProgramData\studio-ads\security-backup\`.
- Échange hors profil et hors dépôt : `C:\ProgramData\studio-ads\exchange\`.
  - `in\` : écrit par le propriétaire, lecture/exécution seule pour le worker ;
  - `out\` : écriture + traversal pour le worker, sans bit de lecture de données ni d'attributs dans l'ACE configurée ;
  - le worker n'a que traversal sur les répertoires parents.
- Refus NTFS explicites `FullControl` pour le worker sur :
  - le profil propriétaire ;
  - la racine du studio ;
  - `storage\` ;
  - `clients\` ;
  - `%USERPROFILE%\.config`, `.ssh`, `.aws` lorsqu'ils existent.
- Règle pare-feu `MarketingStudio-AdsWorker-BlockOutbound` : blocage sortant scopé au SID du worker, en attendant un futur broker explicitement autorisé.
- Durcissement défensif : refus d'exécution des navigateurs installés connus pour le worker lorsque leurs exécutables sont trouvés.
- La probe Python copiée dans `exchange\in\worker_probe.py` est comparée par SHA-256 à la source du dépôt avant chaque test.

## Installation — action administrateur requise

Cette étape modifie le poste : compte local, ACL NTFS, droits de logon, pare-feu et tâche planifiée. Elle ne touche pas à la base SQLite et n'active aucune fonctionnalité Ads.

1. Ouvrir **PowerShell en tant qu'administrateur** (menu Démarrer → Windows PowerShell → Exécuter en tant qu'administrateur, puis valider l'UAC).
2. Exécuter :

```powershell
cd "C:\Users\Dils\Desktop\stadio marketing"
powershell -NoProfile -ExecutionPolicy Bypass -File ".\scripts\ads_isolation\Install-StudioAdsWorker.ps1"
```

Si l'élévation est faite avec un compte administrateur différent de `Dils`, passer explicitement :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File ".\scripts\ads_isolation\Install-StudioAdsWorker.ps1" -OwnerAccount "DESKTOP-88F7BO5\Dils" -OwnerProfile "C:\Users\Dils"
```

`-ExecutionPolicy Bypass` ne désactive pas une frontière de sécurité ; il autorise seulement l'exécution de ce script local dans ce processus PowerShell.

## Test automatisé — côté propriétaire, normalement non élevé

Après installation, dans un terminal ordinaire :

```powershell
cd "C:\Users\Dils\Desktop\stadio marketing"
python scripts\ads_isolation\run_isolation_test.py
```

Le test :

1. effectue un audit statique critique (compte, tâche S4U, ACL, hash de la probe) ;
2. écrit une entrée JSON avec nonce dans `exchange\in\probe-input.json` ;
3. lance `schtasks /run` ;
4. attend le résultat écrit par le worker dans `exchange\out\` ;
5. vérifie indépendamment identité/SID, nonce, hash d'entrée, couverture exacte des probes demandées, lectures interdites, écritures interdites, écriture permise dans `out`, environnement et réseau ;
6. écrit un rapport sans secret dans `reports\generated\ads-isolation\` (ignoré par Git).

Code de sortie :

- `0` : gate complet passé, y compris réseau probant ;
- `1` : probe exécutée mais au moins une exigence a échoué ou n'est pas probante ;
- `2` : impossibilité de lancer correctement le test (audit statique, entrée ou tâche).

## Ce que le test doit démontrer

Sous l'identité réelle `studio-ads-worker` :

- lecture de `storage\marketing-studio.db` → refusée ;
- lecture d'au moins un fichier `clients\<projet>\config.json` → refusée ;
- lecture du profil propriétaire → refusée ;
- lecture des fichiers locaux connus de credentials GSC/Google Ads → refusée ;
- écriture dans la racine du studio, `storage`, `clients`, `exchange\in` et le profil propriétaire → refusée ;
- écriture dans `exchange\out` → autorisée ;
- variables sensibles d'environnement → absentes ;
- connexions TCP probantes vers un listener loopback contrôlé et vers Internet → bloquées.

## Résultat mesuré sur ce poste — 2026-12-01

Rapport conservé : `reports\generated\ads-isolation\ads-isolation-20261201T180957Z-a34a101f84.json` (chemin local ignoré par Git).

**Prouvé dynamiquement sous l'identité réelle `desktop-88f7bo5\studio-ads-worker` (SID `S-1-5-21-1303655445-3765686152-3393091565-1005`) :**

- tâche `S4U + Limited`, Python `C:\Python312\python.exe` lancé avec `-I` ;
- lecture de la base active, de deux configurations clients, du profil propriétaire et de quatre fichiers locaux de credentials connus refusée avec `PermissionError` ;
- création de fichier dans la racine du studio, `storage`, `clients`, `exchange\in` et le profil propriétaire refusée ;
- écriture dans `exchange\out` autorisée ;
- aucune variable d'environnement sensible visible après réduction ;
- connexion TCP externe vers `example.com:80` bloquée (`WinError 10013`).

**Non conforme :** la connexion TCP du worker vers un listener loopback contrôlé `127.0.0.1` ouvert temporairement par le propriétaire a réussi. La règle Windows Firewall standard bloque donc l'accès Internet externe dans ce test, mais ne ferme pas le loopback. En conséquence, `filesystem_isolation_passed=true` mais `full_gate1_passed=false` : le gate 1 complet n'est pas validé.

La voie technique possible pour fermer aussi loopback serait un filtre WFP bas niveau conditionné au SID du worker, avec procédure de désinstallation et tests en VM. Ce chantier n'est pas implémenté ici. En l'état, il ne faut pas connecter le module Ads ni traiter ce worker comme isolé réseau ; la trajectoire de repli hors connexion reste applicable.

## Limites honnêtes à conserver

- Le test prouve l'état au moment de son exécution ; il doit être rejoué avant les futures missions Ads (gate 3).
- Il ne s'agit pas d'une attestation inviolable : le worker peut écrire dans `out`, donc un worker malveillant peut forger un message. L'intégrité raisonnable repose sur la probe copiée en lecture seule, le nonce anti-rejeu et le contrôle côté propriétaire.
- NTFS ne peut pas interdire à un utilisateur standard toutes les écritures imaginables sur Windows (son propre profil/temp notamment). Le périmètre prouvé ici est : aucune écriture dans le studio, les données, les secrets, le profil propriétaire et `exchange\in` ; écriture uniquement dans le canal `out` prévu.
- La filtration Windows du loopback (`127.0.0.1`) diffère réellement de la filtration Internet sur ce poste. Le test la mesure avec un listener contrôlé ; si elle n'est pas bloquée ou si aucune cible n'est probante, le gate complet n'est pas déclaré vert.
- Le blocage des navigateurs connus est une défense en profondeur, pas une preuve qu'aucun exécutable navigateur copié ailleurs ne pourrait jamais exister.
- Si l'exécution non élevée de `schtasks /run` est refusée sur ce poste, cette limitation doit être documentée et corrigée sans contourner les droits Windows.

## Trajectoire de repli

Si l'isolation ne peut pas être démontrée de façon répétable, la trajectoire légitime reste le travail hors connexion : export CSV manuel depuis l'interface Google Ads, import hors ligne, aucune connexion directe et aucun secret Ads accessible au worker.
