# Installe le kit dans un projet existant sans ecraser les fichiers presents.
# Exemple : .\INSTALLER_WINDOWS.ps1 -ProjectPath "D:\MON_PROJET" -DryRun
param(
    [Parameter(Mandatory=$true)]
    [string]$ProjectPath,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$sourceRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$destRoot = [System.IO.Path]::GetFullPath($ProjectPath)
if (-not (Test-Path -LiteralPath $destRoot -PathType Container)) {
    throw "Dossier de projet introuvable : $destRoot"
}
$items = @('AGENTS.md', '.devin')
$installed = 0
$skipped = 0
foreach ($item in $items) {
    $src = Join-Path $sourceRoot $item
    if (-not (Test-Path -LiteralPath $src)) { throw "Source manquante : $src" }
    if (Test-Path -LiteralPath $src -PathType Leaf) {
        $sourceFiles = @(Get-Item -LiteralPath $src)
    } else {
        $sourceFiles = @(Get-ChildItem -LiteralPath $src -File -Recurse -Force)
    }
    foreach ($file in $sourceFiles) {
        $relative = $file.FullName.Substring($sourceRoot.Length).TrimStart([char]'\', [char]'/')
        $destFile = Join-Path $destRoot $relative
        if (Test-Path -LiteralPath $destFile) {
            Write-Host "[DEJA PRESENT - IGNORE] $relative"
            $skipped++
            continue
        }
        if ($DryRun) {
            Write-Host "[SIMULATION] $relative"
        } else {
            $parentDir = Split-Path -Parent $destFile
            if (-not (Test-Path -LiteralPath $parentDir)) {
                New-Item -ItemType Directory -Path $parentDir -Force | Out-Null
            }
            Copy-Item -LiteralPath $file.FullName -Destination $destFile
            Write-Host "[COPIE] $relative"
        }
        $installed++
    }
}
Write-Host "Fichiers nouveaux : $installed ; fichiers conserves : $skipped"
if ($DryRun) { Write-Host 'Aucune modification (simulation).' }
Write-Host 'Ensuite, ouvrir PROMPT_PREMIER_DEMARRAGE.md et coller son texte dans Devin.'
