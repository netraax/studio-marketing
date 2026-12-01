[CmdletBinding()]
param(
    [string]$OwnerAccount = "$env:COMPUTERNAME\$env:USERNAME",
    [string]$WorkerAccount = "studio-ads-worker",
    [string]$StudioRoot = "",
    [string]$BaseRoot = "C:\ProgramData\studio-ads",
    [string]$ExchangeRoot = "",
    [string]$TaskName = "MarketingStudioAdsIsolationProbe",
    [switch]$AsJson
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Continue"

if ([string]::IsNullOrWhiteSpace($StudioRoot)) {
    $scriptDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
    $StudioRoot = (Resolve-Path -LiteralPath (Join-Path $scriptDirectory "..\..")).Path
}
if ([string]::IsNullOrWhiteSpace($ExchangeRoot)) {
    $ExchangeRoot = Join-Path $BaseRoot "exchange"
}

function Test-IsElevated {
    $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object System.Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([System.Security.Principal.WindowsBuiltInRole]::Administrator)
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

function Get-RightsValue {
    param([Parameter(Mandatory=$true)][string[]]$Names)
    $value = 0
    foreach ($name in $Names) {
        $value = $value -bor [int][System.Security.AccessControl.FileSystemRights]::$name
    }
    return $value
}

function Get-AclWorkerRights {
    param(
        [Parameter(Mandatory=$true)][string]$Path,
        [Parameter(Mandatory=$true)][string]$WorkerSid,
        [Parameter(Mandatory=$true)][System.Security.AccessControl.AccessControlType]$Type
    )
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    try {
        $acl = Get-Acl -LiteralPath $Path -ErrorAction Stop
    } catch {
        return $null
    }
    $bits = 0
    foreach ($rule in $acl.Access) {
        if ((Get-RuleSidString -Rule $rule) -eq $WorkerSid -and $rule.AccessControlType -eq $Type) {
            $bits = $bits -bor [int]$rule.FileSystemRights
        }
    }
    return $bits
}

function Test-AceBits {
    param(
        [Parameter(Mandatory=$true)][string]$Path,
        [Parameter(Mandatory=$true)][string]$WorkerSid,
        [Parameter(Mandatory=$true)][int]$RequiredBits,
        [Parameter(Mandatory=$true)][System.Security.AccessControl.AccessControlType]$Type
    )
    $bits = Get-AclWorkerRights -Path $Path -WorkerSid $WorkerSid -Type $Type
    if ($null -eq $bits) { return $false }
    return (($bits -band $RequiredBits) -eq $RequiredBits)
}

function Add-Check {
    param(
        [Parameter(Mandatory=$true)]
        [AllowEmptyCollection()]
        [System.Collections.ArrayList]$Checks,
        [Parameter(Mandatory=$true)][string]$Id,
        [Parameter(Mandatory=$true)][bool]$Passed,
        [Parameter(Mandatory=$true)][string]$Detail,
        [bool]$Critical = $true
    )
    [void]$Checks.Add([ordered]@{ id = $Id; passed = $Passed; detail = $Detail; critical = $Critical })
}

$checks = New-Object System.Collections.ArrayList
$warnings = @()
$elevated = Test-IsElevated
$studioFull = [System.IO.Path]::GetFullPath($StudioRoot).TrimEnd('\')
$exchangeFull = [System.IO.Path]::GetFullPath($ExchangeRoot).TrimEnd('\')
$inDir = Join-Path $exchangeFull "in"
$outDir = Join-Path $exchangeFull "out"

$worker = Get-LocalUser -Name $WorkerAccount -ErrorAction SilentlyContinue
$workerExists = $null -ne $worker
Add-Check -Checks $checks -Id "worker_exists" -Passed $workerExists -Detail $(if ($workerExists) { "compte local présent" } else { "compte local absent" })
$workerSid = $null
if ($workerExists) {
    $workerSid = $worker.Sid.Value
    Add-Check -Checks $checks -Id "worker_enabled" -Passed ([bool]$worker.Enabled) -Detail "Enabled=$($worker.Enabled)"
    $isAdmin = $false
    $adminCheckKnown = $true
    try {
        $adminGroup = Get-LocalGroup -SID "S-1-5-32-544" -ErrorAction Stop
        foreach ($member in (Get-LocalGroupMember -Group $adminGroup -ErrorAction Stop)) {
            $memberSid = $null
            try { $memberSid = $member.Sid.Value } catch {}
            if ($memberSid -eq $workerSid) { $isAdmin = $true }
        }
    } catch {
        $adminCheckKnown = $false
        $warnings += "impossible de lire le groupe Administrateurs: $($_.Exception.Message)"
    }
    Add-Check -Checks $checks -Id "worker_not_admin" -Passed ($adminCheckKnown -and -not $isAdmin) -Detail "membre Administrateurs=$isAdmin; vérifié=$adminCheckKnown"
}

$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
$taskExists = $null -ne $task
Add-Check -Checks $checks -Id "scheduled_task_exists" -Passed $taskExists -Detail $(if ($taskExists) { "tâche présente" } else { "tâche absente" })
$taskPrincipalOk = $false
$taskDetail = "tâche absente"
if ($taskExists) {
    $principal = $task.Principal
    $taskDetail = "UserId=$($principal.UserId); LogonType=$($principal.LogonType); RunLevel=$($principal.RunLevel)"
    $taskPrincipalOk = ($principal.UserId -match [regex]::Escape($WorkerAccount)) -and ([string]$principal.LogonType -eq "S4U") -and ([string]$principal.RunLevel -eq "Limited")
}
Add-Check -Checks $checks -Id "scheduled_task_s4u_limited" -Passed $taskPrincipalOk -Detail $taskDetail

$taskPythonIsolated = $false
$taskPythonDetail = "tâche absente"
if ($taskExists) {
    $actions = @($task.Actions)
    if ($actions.Count -gt 0) {
        $firstAction = $actions[0]
        $taskPythonDetail = "Execute=$($firstAction.Execute); Arguments=$($firstAction.Arguments)"
        $taskPythonIsolated = ($firstAction.Arguments -match "^\s*-I\s")
    } else {
        $taskPythonDetail = "aucune action"
    }
}
Add-Check -Checks $checks -Id "scheduled_task_python_isolated" -Passed $taskPythonIsolated -Detail $taskPythonDetail

if ($workerSid) {
    $traverse = Get-RightsValue -Names @("Traverse", "Synchronize")
    $readExecute = Get-RightsValue -Names @("ReadAndExecute", "Synchronize")
    $writeTraverse = Get-RightsValue -Names @("Write", "Traverse", "Synchronize")
    $fullControl = Get-RightsValue -Names @("FullControl")

    Add-Check -Checks $checks -Id "exchange_in_readable" -Passed (Test-AceBits -Path $inDir -WorkerSid $workerSid -RequiredBits $readExecute -Type ([System.Security.AccessControl.AccessControlType]::Allow)) -Detail "ACL worker ReadAndExecute sur in/"
    Add-Check -Checks $checks -Id "exchange_out_writable" -Passed (Test-AceBits -Path $outDir -WorkerSid $workerSid -RequiredBits $writeTraverse -Type ([System.Security.AccessControl.AccessControlType]::Allow)) -Detail "ACL worker Write+Traverse sur out/"

    $outAllowBits = Get-AclWorkerRights -Path $outDir -WorkerSid $workerSid -Type ([System.Security.AccessControl.AccessControlType]::Allow)
    $outHasReadData = $false
    if ($null -ne $outAllowBits) {
        $outHasReadData = (($outAllowBits -band 1) -ne 0) -or (($outAllowBits -band 128) -ne 0)
    }
    Add-Check -Checks $checks -Id "exchange_out_no_read_bits" -Passed (-not $outHasReadData) -Detail "bits de lecture données/attributs présents=$outHasReadData"

    $requiredProtected = @(
        @{ Path = $env:USERPROFILE; Id = "deny_owner_profile" },
        @{ Path = $studioFull; Id = "deny_studio_root" },
        @{ Path = (Join-Path $studioFull "storage"); Id = "deny_storage" },
        @{ Path = (Join-Path $studioFull "clients"); Id = "deny_clients" }
    )
    foreach ($item in $requiredProtected) {
        $ok = Test-AceBits -Path $item.Path -WorkerSid $workerSid -RequiredBits $fullControl -Type ([System.Security.AccessControl.AccessControlType]::Deny)
        Add-Check -Checks $checks -Id $item.Id -Passed $ok -Detail "refus FullControl worker sur $($item.Path)"
    }
}

$probeSource = Join-Path (Join-Path $studioFull "scripts") "ads_isolation\worker_probe.py"
$probeCopy = Join-Path $inDir "worker_probe.py"
$hashOk = $false
$hashDetail = "copie absente"
if ((Test-Path -LiteralPath $probeSource) -and (Test-Path -LiteralPath $probeCopy)) {
    $sourceHash = (Get-FileHash -LiteralPath $probeSource -Algorithm SHA256).Hash.ToLowerInvariant()
    $copyHash = (Get-FileHash -LiteralPath $probeCopy -Algorithm SHA256).Hash.ToLowerInvariant()
    $hashOk = $sourceHash -eq $copyHash
    $hashDetail = "sha256 source=$sourceHash copie=$copyHash"
}
Add-Check -Checks $checks -Id "worker_probe_copy_integrity" -Passed $hashOk -Detail $hashDetail

$firewallStatus = [ordered]@{ status = "not_verified"; detail = "" }
try {
    $rule = Get-NetFirewallRule -Name "MarketingStudio-AdsWorker-BlockOutbound" -ErrorAction Stop
    $firewallStatus.status = if ([string]$rule.Enabled -eq "True") { "present_enabled" } else { "present_disabled" }
    $firewallStatus.detail = "DisplayName=$($rule.DisplayName); Direction=$($rule.Direction); Action=$($rule.Action)"
} catch {
    if ($elevated) {
        $firewallStatus.status = "absent_or_unreadable"
    } else {
        $firewallStatus.status = "not_verified_requires_admin"
    }
    $firewallStatus.detail = $_.Exception.Message
}
if ($firewallStatus.status -eq "present_enabled") {
    Add-Check -Checks $checks -Id "firewall_outbound_block" -Passed $true -Detail $firewallStatus.detail -Critical $false
} else {
    Add-Check -Checks $checks -Id "firewall_outbound_block" -Passed $false -Detail $firewallStatus.status -Critical $false
    $warnings += "pare-feu non confirmé statiquement; la probe dynamique et/ou une vérification admin reste nécessaire"
}

$userRightsStatus = "not_verified_requires_admin"
if ($elevated) {
    $userRightsStatus = "not_verified_static_script_does_not_reconfigure"
}
Add-Check -Checks $checks -Id "user_rights_static" -Passed $false -Detail $userRightsStatus -Critical $false
$warnings += "droits SeBatch/DenyInteractive vérifiés seulement lors de l'installation ou par un audit administrateur"

$criticalFailures = @($checks | Where-Object { $_.critical -and -not $_.passed })
$result = [ordered]@{
    checked_utc = (Get-Date).ToUniversalTime().ToString("o")
    elevated = $elevated
    worker_account = $WorkerAccount
    worker_sid = $workerSid
    studio_root = $studioFull
    exchange_root = $exchangeFull
    checks = $checks
    critical_failures = @($criticalFailures | ForEach-Object { $_.id })
    static_passed = ($criticalFailures.Count -eq 0)
    warnings = $warnings
    firewall = $firewallStatus
}

if ($AsJson) {
    $result | ConvertTo-Json -Depth 8
} else {
    $result | Format-List
    if ($result.static_passed) {
        Write-Host "Audit statique critique: PASS" -ForegroundColor Green
    } else {
        Write-Host "Audit statique critique: FAIL" -ForegroundColor Red
    }
}
