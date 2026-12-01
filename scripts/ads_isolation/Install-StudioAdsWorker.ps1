[CmdletBinding()]
param(
    [string]$OwnerAccount = "$env:COMPUTERNAME\$env:USERNAME",
    [string]$OwnerProfile = $env:USERPROFILE,
    [string]$WorkerAccount = "studio-ads-worker",
    [string]$StudioRoot = "",
    [string]$BaseRoot = "C:\ProgramData\studio-ads",
    [string]$ExchangeRoot = "",
    [string]$TaskName = "MarketingStudioAdsIsolationProbe",
    [switch]$SkipUserRights,
    [switch]$SkipNetworkFirewall,
    [switch]$SkipBrowserHardening
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Test-IsElevated {
    $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object System.Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([System.Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Resolve-AccountSid {
    param([Parameter(Mandatory=$true)][string]$Account)
    return (New-Object System.Security.Principal.NTAccount($Account)).Translate([System.Security.Principal.SecurityIdentifier]).Value
}

function Get-RuleSidString {
    param([Parameter(Mandatory=$true)]$Rule)
    try {
        if ($Rule.IdentityReference -is [System.Security.Principal.SecurityIdentifier]) {
            return $Rule.IdentityReference.Value
        }
        return $Rule.IdentityReference.Translate([System.Security.Principal.SecurityIdentifier]).Value
    } catch {
        return $null
    }
}

function New-FileSystemRule {
    param(
        [Parameter(Mandatory=$true)][string]$Sid,
        [Parameter(Mandatory=$true)][System.Security.AccessControl.FileSystemRights]$Rights,
        [Parameter(Mandatory=$true)][System.Security.AccessControl.InheritanceFlags]$Inheritance,
        [System.Security.AccessControl.AccessControlType]$Type = [System.Security.AccessControl.AccessControlType]::Allow
    )
    $identity = New-Object System.Security.Principal.SecurityIdentifier($Sid)
    return New-Object System.Security.AccessControl.FileSystemAccessRule(
        $identity,
        $Rights,
        $Inheritance,
        [System.Security.AccessControl.PropagationFlags]::None,
        $Type
    )
}

function Get-Rights {
    param([Parameter(Mandatory=$true)][string[]]$Names)
    $value = 0
    foreach ($name in $Names) {
        $value = $value -bor [int][System.Security.AccessControl.FileSystemRights]::$name
    }
    return [System.Security.AccessControl.FileSystemRights]$value
}

function Reset-DirectoryAcl {
    param(
        [Parameter(Mandatory=$true)][string]$Path,
        [Parameter(Mandatory=$true)][array]$Rules
    )
    $acl = New-Object System.Security.AccessControl.DirectorySecurity
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($rule in $Rules) {
        $acl.AddAccessRule($rule)
    }
    Set-Acl -LiteralPath $Path -AclObject $acl
}

function Ensure-DenyAccess {
    param(
        [Parameter(Mandatory=$true)][string]$Path,
        [Parameter(Mandatory=$true)][string]$WorkerSid,
        [Parameter(Mandatory=$true)][System.Security.AccessControl.FileSystemRights]$Rights,
        [switch]$NoInheritance
    )
    if (-not (Test-Path -LiteralPath $Path)) {
        return [ordered]@{ path = $Path; status = "missing" }
    }

    $item = Get-Item -LiteralPath $Path -Force
    $acl = Get-Acl -LiteralPath $Path
    $already = $false
    foreach ($rule in $acl.Access) {
        $ruleSid = Get-RuleSidString -Rule $rule
        if ($ruleSid -eq $WorkerSid -and $rule.AccessControlType -eq [System.Security.AccessControl.AccessControlType]::Deny) {
            $hasAllRights = (([int]$rule.FileSystemRights -band [int]$Rights) -eq [int]$Rights)
            if ($hasAllRights) {
                $already = $true
                break
            }
        }
    }

    if (-not $already) {
        if ($item.PSIsContainer -and -not $NoInheritance) {
            $inheritance = [System.Security.AccessControl.InheritanceFlags]([int][System.Security.AccessControl.InheritanceFlags]::ContainerInherit -bor [int][System.Security.AccessControl.InheritanceFlags]::ObjectInherit)
        } else {
            $inheritance = [System.Security.AccessControl.InheritanceFlags]::None
        }
        $deny = New-FileSystemRule -Sid $WorkerSid -Rights $Rights -Inheritance $inheritance -Type ([System.Security.AccessControl.AccessControlType]::Deny)
        $acl.AddAccessRule($deny)
        Set-Acl -LiteralPath $Path -AclObject $acl
        return [ordered]@{ path = $Path; status = "deny_added" }
    }
    return [ordered]@{ path = $Path; status = "already_denied" }
}

function Ensure-UserRightsAssignments {
    param(
        [Parameter(Mandatory=$true)][string]$WorkerSid,
        [Parameter(Mandatory=$true)][string]$BackupRoot
    )
    New-Item -ItemType Directory -Force -Path $BackupRoot | Out-Null
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $exportPath = Join-Path $env:TEMP ("studio-ads-user-rights-" + $stamp + ".inf")
    $databasePath = Join-Path $env:TEMP ("studio-ads-user-rights-" + $stamp + ".sdb")
    $backupPath = Join-Path $BackupRoot ("user-rights-before-" + $stamp + ".inf")

    & secedit.exe /export /cfg $exportPath /areas USER_RIGHTS | Out-Null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $exportPath)) {
        throw "secedit export a échoué (code $LASTEXITCODE)"
    }
    Copy-Item -LiteralPath $exportPath -Destination $backupPath -Force

    $list = New-Object System.Collections.ArrayList
    [void]$list.AddRange([string[]](Get-Content -LiteralPath $exportPath))

    $rightsToEnsure = @(
        "SeBatchLogonRight",
        "SeDenyInteractiveLogonRight",
        "SeDenyNetworkLogonRight"
    )
    $sectionIndex = -1
    for ($i = 0; $i -lt $list.Count; $i++) {
        if ($list[$i] -match "^\s*\[Privilege Rights\]\s*$") {
            $sectionIndex = $i
            break
        }
    }
    if ($sectionIndex -lt 0) {
        [void]$list.Add("")
        [void]$list.Add("[Privilege Rights]")
        $sectionIndex = $list.Count - 1
    }

    foreach ($right in $rightsToEnsure) {
        $lineIndex = -1
        for ($i = $sectionIndex + 1; $i -lt $list.Count; $i++) {
            if ($list[$i] -match "^\s*\[") { break }
            if ($list[$i] -match ("^\s*" + [regex]::Escape($right) + "\s*=")) {
                $lineIndex = $i
                break
            }
        }
        if ($lineIndex -ge 0) {
            $line = [string]$list[$lineIndex]
            if ($line -notmatch [regex]::Escape($WorkerSid)) {
                $parts = $line -split "=", 2
                $existing = ""
                if ($parts.Count -gt 1) { $existing = $parts[1].Trim() }
                if ([string]::IsNullOrWhiteSpace($existing)) {
                    $list[$lineIndex] = "$right = *$WorkerSid"
                } else {
                    $list[$lineIndex] = "$right = $existing,*$WorkerSid"
                }
            }
        } else {
            [void]$list.Insert($sectionIndex + 1, "$right = *$WorkerSid")
            $sectionIndex++
        }
    }

    Set-Content -LiteralPath $exportPath -Value $list -Encoding Unicode
    if (Test-Path -LiteralPath $databasePath) {
        Remove-Item -LiteralPath $databasePath -Force
    }
    & secedit.exe /configure /db $databasePath /cfg $exportPath /areas USER_RIGHTS | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "secedit configure a échoué (code $LASTEXITCODE). Sauvegarde: $backupPath"
    }

    Remove-Item -LiteralPath $exportPath -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $databasePath -Force -ErrorAction SilentlyContinue
    return [ordered]@{ status = "configured"; backup = $backupPath; rights = $rightsToEnsure }
}

function Find-SystemPython {
    param([Parameter(Mandatory=$true)][string]$OwnerProfile)
    $candidates = New-Object System.Collections.Generic.List[string]
    $command = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($command -and $command.Source) { [void]$candidates.Add($command.Source) }
    foreach ($candidate in @(
        "C:\Python312\python.exe",
        "C:\Python311\python.exe",
        "C:\Python310\python.exe",
        "C:\Program Files\Python312\python.exe",
        "C:\Program Files\Python311\python.exe",
        "C:\Program Files\Python310\python.exe"
    )) {
        [void]$candidates.Add($candidate)
    }

    $ownerFull = [System.IO.Path]::GetFullPath($OwnerProfile).TrimEnd('\')
    foreach ($candidate in ($candidates | Select-Object -Unique)) {
        if (-not (Test-Path -LiteralPath $candidate)) { continue }
        $full = [System.IO.Path]::GetFullPath($candidate)
        if ($full.StartsWith($ownerFull, [System.StringComparison]::OrdinalIgnoreCase)) { continue }
        return $full
    }
    throw "Python système introuvable hors du profil propriétaire. Installer Python pour tous les utilisateurs ou passer un chemin explicite au script."
}

if ([string]::IsNullOrWhiteSpace($StudioRoot)) {
    $scriptDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
    $StudioRoot = (Resolve-Path -LiteralPath (Join-Path $scriptDirectory "..\..")).Path
}
if ([string]::IsNullOrWhiteSpace($ExchangeRoot)) {
    $ExchangeRoot = Join-Path $BaseRoot "exchange"
}

if (-not (Test-IsElevated)) {
    Write-Host "ERREUR: ce script doit être exécuté dans un terminal PowerShell élevé (administrateur)." -ForegroundColor Red
    Write-Host "Il crée le compte local, modifie les ACL NTFS, les droits de logon, le pare-feu et la tâche planifiée."
    exit 1
}

$studioFull = [System.IO.Path]::GetFullPath($StudioRoot).TrimEnd('\')
$ownerProfileFull = [System.IO.Path]::GetFullPath($OwnerProfile).TrimEnd('\')
$baseFull = [System.IO.Path]::GetFullPath($BaseRoot).TrimEnd('\')
$exchangeFull = [System.IO.Path]::GetFullPath($ExchangeRoot).TrimEnd('\')

if (-not (Test-Path -LiteralPath $studioFull)) { throw "StudioRoot introuvable: $studioFull" }
if (-not (Test-Path -LiteralPath $ownerProfileFull)) { throw "OwnerProfile introuvable: $ownerProfileFull" }
if ($exchangeFull.StartsWith($studioFull, [System.StringComparison]::OrdinalIgnoreCase) -or
    $exchangeFull.StartsWith($ownerProfileFull, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "ExchangeRoot doit être hors du studio et du profil propriétaire: $exchangeFull"
}
if (-not $exchangeFull.StartsWith($baseFull + "\", [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "ExchangeRoot doit être strictement sous BaseRoot dans cette version: $exchangeFull"
}
$ownerShortName = ($OwnerAccount -split "\\")[-1]
if ($WorkerAccount -ieq $ownerShortName) {
    throw "WorkerAccount ne peut pas être le compte propriétaire"
}
$forbiddenBaseRoots = @(
    [System.IO.Path]::GetPathRoot($baseFull),
    [System.IO.Path]::GetFullPath($env:SystemRoot).TrimEnd('\'),
    [System.IO.Path]::GetFullPath($env:ProgramFiles).TrimEnd('\'),
    [System.IO.Path]::GetFullPath(${env:ProgramFiles(x86)}).TrimEnd('\'),
    "C:\Users"
)
if ($forbiddenBaseRoots -contains $baseFull) {
    throw "BaseRoot trop large ou système: $baseFull"
}
foreach ($pathToInspect in @($baseFull, $exchangeFull)) {
    if ((Test-Path -LiteralPath $pathToInspect) -and ((Get-Item -LiteralPath $pathToInspect -Force).Attributes -band [System.IO.FileAttributes]::ReparsePoint)) {
        throw "Chemin d'échange en jonction/reparse point refusé: $pathToInspect"
    }
}

$summary = [ordered]@{
    started_utc = (Get-Date).ToUniversalTime().ToString("o")
    worker_account = $WorkerAccount
    owner_account = $OwnerAccount
    studio_root = $studioFull
    exchange_root = $exchangeFull
    task_name = $TaskName
    actions = @()
    warnings = @()
}

$pythonExe = Find-SystemPython -OwnerProfile $ownerProfileFull
$summary.python_executable = $pythonExe

Write-Host "Configuration du compte worker $WorkerAccount..."
$worker = Get-LocalUser -Name $WorkerAccount -ErrorAction SilentlyContinue
$workerCreated = $false
$bytes = New-Object byte[] 48
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $rng.GetBytes($bytes)
    $password = [Convert]::ToBase64String($bytes) + "Aa1!"
    $securePassword = ConvertTo-SecureString -String $password -AsPlainText -Force
    if (-not $worker) {
        New-LocalUser -Name $WorkerAccount -Password $securePassword -FullName "Studio Ads Worker" -Description "Worker Ads isole - usage non interactif" -PasswordNeverExpires -UserMayNotChangePassword -AccountNeverExpires | Out-Null
        $workerCreated = $true
    } else {
        if (-not $worker.Enabled) {
            Enable-LocalUser -Name $WorkerAccount
        }
        Set-LocalUser -Name $WorkerAccount -Password $securePassword
        $summary.warnings += "mot de passe du worker réinitialisé en mémoire pour réenregistrer la tâche S4U; il n'est ni affiché ni persisté"
    }
    $worker = Get-LocalUser -Name $WorkerAccount -ErrorAction Stop
} finally {
    if ($rng) { $rng.Dispose() }
    if ($bytes) { [Array]::Clear($bytes, 0, $bytes.Length) }
    Remove-Variable -Name securePassword -ErrorAction SilentlyContinue
}
$workerSid = $worker.Sid.Value
$summary.worker_sid = $workerSid
$summary.worker_created = $workerCreated

$privilegedGroups = @(
    @{ Sid = "S-1-5-32-544"; Label = "Administrateurs" },
    @{ Sid = "S-1-5-32-551"; Label = "Opérateurs de sauvegarde" },
    @{ Sid = "S-1-5-32-547"; Label = "Utilisateurs avec pouvoir" },
    @{ Sid = "S-1-5-32-555"; Label = "Utilisateurs du Bureau à distance" }
)
$removedGroups = @()
foreach ($groupInfo in $privilegedGroups) {
    try {
        $group = Get-LocalGroup -SID $groupInfo.Sid -ErrorAction Stop
        $members = @(Get-LocalGroupMember -Group $group -ErrorAction Stop)
        foreach ($member in $members) {
            $memberSid = $null
            try { $memberSid = $member.Sid.Value } catch {}
            if ($memberSid -eq $workerSid) {
                Remove-LocalGroupMember -Group $group -Member $worker.Name -ErrorAction Stop
                $removedGroups += $group.Name
            }
        }
        $remaining = @(Get-LocalGroupMember -Group $group -ErrorAction Stop | Where-Object { $_.Sid.Value -eq $workerSid })
        if ($remaining.Count -gt 0) {
            throw "le worker reste membre du groupe privilégié $($group.Name)"
        }
    } catch {
        throw "Impossible de vérifier/retirer le worker du groupe privilégié $($groupInfo.Label): $($_.Exception.Message)"
    }
}
if ($removedGroups.Count -gt 0) {
    $summary.warnings += "Le worker a été retiré de groupes privilégiés: $($removedGroups -join ', ')"
}
$summary.actions += "compte local présent, activé et vérifié hors groupes privilégiés connus"

$ownerSid = Resolve-AccountSid -Account $OwnerAccount
$systemSid = "S-1-5-18"
$adminsSid = "S-1-5-32-544"
$inheritAll = [System.Security.AccessControl.InheritanceFlags]([int][System.Security.AccessControl.InheritanceFlags]::ContainerInherit -bor [int][System.Security.AccessControl.InheritanceFlags]::ObjectInherit)
$inheritNone = [System.Security.AccessControl.InheritanceFlags]::None
$full = Get-Rights -Names @("FullControl")
$traverseOnly = Get-Rights -Names @("Traverse", "Synchronize")
$readExecute = Get-Rights -Names @("ReadAndExecute", "Synchronize")
$writeTraverse = Get-Rights -Names @("Write", "Traverse", "Synchronize")
$writeOnly = Get-Rights -Names @("Write", "Synchronize")
$inheritContainers = [System.Security.AccessControl.InheritanceFlags]::ContainerInherit
$inheritObjects = [System.Security.AccessControl.InheritanceFlags]::ObjectInherit

Write-Host "Création et verrouillage de l'espace d'échange..."
$inDir = Join-Path $exchangeFull "in"
$outDir = Join-Path $exchangeFull "out"
New-Item -ItemType Directory -Force -Path $inDir | Out-Null
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

$baseRules = @(
    (New-FileSystemRule -Sid $ownerSid -Rights $full -Inheritance $inheritAll),
    (New-FileSystemRule -Sid $systemSid -Rights $full -Inheritance $inheritAll),
    (New-FileSystemRule -Sid $adminsSid -Rights $full -Inheritance $inheritAll),
    (New-FileSystemRule -Sid $workerSid -Rights $traverseOnly -Inheritance $inheritNone)
)
Reset-DirectoryAcl -Path $baseFull -Rules $baseRules
Reset-DirectoryAcl -Path $exchangeFull -Rules $baseRules

$inRules = @(
    (New-FileSystemRule -Sid $ownerSid -Rights $full -Inheritance $inheritAll),
    (New-FileSystemRule -Sid $systemSid -Rights $full -Inheritance $inheritAll),
    (New-FileSystemRule -Sid $adminsSid -Rights $full -Inheritance $inheritAll),
    (New-FileSystemRule -Sid $workerSid -Rights $readExecute -Inheritance $inheritAll)
)
Reset-DirectoryAcl -Path $inDir -Rules $inRules

$outRules = @(
    (New-FileSystemRule -Sid $ownerSid -Rights $full -Inheritance $inheritAll),
    (New-FileSystemRule -Sid $systemSid -Rights $full -Inheritance $inheritAll),
    (New-FileSystemRule -Sid $adminsSid -Rights $full -Inheritance $inheritAll),
    (New-FileSystemRule -Sid $workerSid -Rights $writeTraverse -Inheritance $inheritContainers),
    (New-FileSystemRule -Sid $workerSid -Rights $writeOnly -Inheritance $inheritObjects)
)
Reset-DirectoryAcl -Path $outDir -Rules $outRules
$summary.actions += "ACL exchange: in=lecture/exécution worker, out=écriture+traversal sans lecture"

Write-Host "Application des refus NTFS sur les zones sensibles..."
$denyResults = @()
$fullControlRight = Get-Rights -Names @("FullControl")
$protectedPaths = @(
    $ownerProfileFull,
    $studioFull,
    (Join-Path $studioFull "storage"),
    (Join-Path $studioFull "clients"),
    (Join-Path $ownerProfileFull ".config"),
    (Join-Path $ownerProfileFull ".ssh"),
    (Join-Path $ownerProfileFull ".aws")
) | Select-Object -Unique
foreach ($path in $protectedPaths) {
    if ($path -eq $ownerProfileFull) {
        $denyResults += Ensure-DenyAccess -Path $path -WorkerSid $workerSid -Rights $fullControlRight -NoInheritance
    } else {
        $denyResults += Ensure-DenyAccess -Path $path -WorkerSid $workerSid -Rights $fullControlRight
    }
}
$summary.protected_paths = $denyResults

if (-not $SkipBrowserHardening) {
    Write-Host "Blocage défensif des navigateurs installés pour le worker..."
    $pf86 = ${env:ProgramFiles(x86)}
    $browserCandidates = @()
    if ($pf86) {
        $browserCandidates += @(
            (Join-Path $pf86 "Microsoft\Edge\Application\msedge.exe"),
            (Join-Path $pf86 "Google\Chrome\Application\chrome.exe"),
            (Join-Path $pf86 "BraveSoftware\Brave-Browser\Application\brave.exe"),
            (Join-Path $pf86 "Opera\opera.exe")
        )
    }
    if ($env:ProgramFiles) {
        $browserCandidates += @(
            (Join-Path $env:ProgramFiles "Microsoft\Edge\Application\msedge.exe"),
            (Join-Path $env:ProgramFiles "Google\Chrome\Application\chrome.exe"),
            (Join-Path $env:ProgramFiles "Mozilla Firefox\firefox.exe"),
            (Join-Path $env:ProgramFiles "BraveSoftware\Brave-Browser\Application\brave.exe"),
            (Join-Path $env:ProgramFiles "Opera\opera.exe")
        )
    }
    $executeDenyRight = Get-Rights -Names @("ReadAndExecute", "Synchronize")
    $browserResults = @()
    foreach ($browserPath in ($browserCandidates | Select-Object -Unique)) {
        if (Test-Path -LiteralPath $browserPath) {
            $browserResults += Ensure-DenyAccess -Path $browserPath -WorkerSid $workerSid -Rights $executeDenyRight
        }
    }
    $summary.browser_hardening = $browserResults
} else {
    $summary.warnings += "durcissement navigateur ignoré par paramètre"
}

if (-not $SkipUserRights) {
    Write-Host "Configuration des droits de logon (batch requis, interactif/réseau refusé)..."
    $backupRoot = Join-Path $baseFull "security-backup"
    $summary.user_rights = Ensure-UserRightsAssignments -WorkerSid $workerSid -BackupRoot $backupRoot
} else {
    $summary.warnings += "droits utilisateur ignorés par paramètre; la tâche S4U peut échouer sans SeBatchLogonRight"
}

if (-not $SkipNetworkFirewall) {
    Write-Host "Ajout du blocage pare-feu sortant scopé au worker..."
    $firewallRuleName = "MarketingStudio-AdsWorker-BlockOutbound"
    $existingRule = Get-NetFirewallRule -Name $firewallRuleName -ErrorAction SilentlyContinue
    if ($existingRule) {
        Remove-NetFirewallRule -Name $firewallRuleName -Confirm:$false
    }
    $workerFirewallSddl = "D:(A;;CC;;;$workerSid)"
    New-NetFirewallRule -Name $firewallRuleName -DisplayName "Marketing Studio - Ads worker outbound block" -Description "Bloque tout trafic sortant initié par studio-ads-worker en attendant un broker explicitement autorisé." -Direction Outbound -Action Block -Profile Any -Enabled True -LocalUser $workerFirewallSddl | Out-Null
    $summary.firewall_rule = $firewallRuleName
} else {
    $summary.warnings += "pare-feu ignoré par paramètre; isolation réseau non prouvée"
}

Write-Host "Installation de la probe worker et de la tâche planifiée S4U..."
$probeSource = Join-Path $PSScriptRoot "worker_probe.py"
if (-not (Test-Path -LiteralPath $probeSource)) { throw "worker_probe.py introuvable: $probeSource" }
$probeDestination = Join-Path $inDir "worker_probe.py"
Copy-Item -LiteralPath $probeSource -Destination $probeDestination -Force
$inputFile = Join-Path $inDir "probe-input.json"

$actionArguments = '"' + $probeDestination + '" "' + $inputFile + '"'
$workerNtAccount = (New-Object System.Security.Principal.SecurityIdentifier($workerSid)).Translate([System.Security.Principal.NTAccount]).Value
$scheduler = New-Object -ComObject "Schedule.Service"
$scheduler.Connect()
$taskDefinition = $scheduler.NewTask(0)
$taskDefinition.RegistrationInfo.Description = "Probe d'isolation OS du module Marketing Studio Ads. Exécution à la demande uniquement, identité studio-ads-worker, S4U."
$taskDefinition.Principal.UserId = $workerNtAccount
$taskDefinition.Principal.LogonType = 2
$taskDefinition.Principal.RunLevel = 0
$taskDefinition.Settings.StartWhenAvailable = $true
$taskDefinition.Settings.DisallowStartIfOnBatteries = $false
$taskDefinition.Settings.StopIfGoingOnBatteries = $false
$taskDefinition.Settings.ExecutionTimeLimit = "PT5M"
$execAction = $taskDefinition.Actions.Create(0)
$execAction.Path = $pythonExe
$execAction.Arguments = "-I " + $actionArguments
$execAction.WorkingDirectory = $inDir
try {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    }
    $registeredTask = $scheduler.GetFolder("\").RegisterTaskDefinition($TaskName, $taskDefinition, 6, $workerNtAccount, $password, 2)
} finally {
    Remove-Variable -Name password -ErrorAction SilentlyContinue
}
try {
    $scheduler = New-Object -ComObject "Schedule.Service"
    $scheduler.Connect()
    $registeredTask = $scheduler.GetFolder("\").GetTask($TaskName)
    $securityDescriptor = $registeredTask.GetSecurityDescriptor(0xF)
    $ownerRunAce = "(A;;FRFX;;;$ownerSid)"
    if ($securityDescriptor -notmatch [regex]::Escape($ownerRunAce)) {
        $registeredTask.SetSecurityDescriptor($securityDescriptor + $ownerRunAce, 0)
        $summary.actions += "droit lecture/exécution de la tâche accordé au propriétaire uniquement"
    } else {
        $summary.actions += "le descripteur de sécurité de la tâche mentionne déjà le propriétaire"
    }
} catch {
    $summary.warnings += "impossible d'ajouter explicitement le droit de déclenchement de la tâche au propriétaire: $($_.Exception.Message)"
}
$summary.actions += "tâche planifiée S4U enregistrée; aucun mot de passe stocké par le planificateur"

$statePath = Join-Path $baseFull "install-state.json"
$summary.finished_utc = (Get-Date).ToUniversalTime().ToString("o")
$summary | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $statePath -Encoding UTF8

Write-Host ""
Write-Host "Installation terminée." -ForegroundColor Green
Write-Host "État écrit dans $statePath"
Write-Host "Le mot de passe initial du compte n'a été ni affiché ni enregistré; la tâche utilise S4U et ne le stocke pas."
Write-Host "Prochaine étape côté propriétaire non élevé:"
Write-Host "  python scripts\ads_isolation\run_isolation_test.py"
