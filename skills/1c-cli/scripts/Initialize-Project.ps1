[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Project,
    [ValidateSet('Cursor', 'Codex', 'Claude Code', 'Kimi')][string]$Profile,
    [switch]$DryRun,
    [switch]$CheckOnly,
    [switch]$PrepareProject
)

$ErrorActionPreference = 'Stop'
if (-not ($Profile -or $CheckOnly -or $PrepareProject)) { return }

$projectDir = Get-Item -LiteralPath $Project
if ($projectDir -isnot [IO.DirectoryInfo]) { throw 'Project must be an existing directory.' }
$setup = Join-Path $PSScriptRoot '../../onec-setup'

if ($CheckOnly) {
    $diagnosticArgs = @{ Project = $projectDir.FullName }
    if ($Profile) { $diagnosticArgs.Assistant = $Profile }
    & (Join-Path $setup 'scripts/Test-Environment.ps1') @diagnosticArgs
    return
}

$files = [ordered]@{}
if ($Profile -eq 'Cursor') {
    $files['.cursorignore'] = Join-Path $PSScriptRoot '../templates/cursorignore.template'
}
if ($PrepareProject) {
    $hasClaudeGuide = $Profile -eq 'Claude Code' -and (
        (Test-Path -LiteralPath (Join-Path $projectDir.FullName 'CLAUDE.md') -PathType Leaf) -or
        (Test-Path -LiteralPath (Join-Path $projectDir.FullName '.claude/CLAUDE.md') -PathType Leaf))
    if (-not $hasClaudeGuide) { $files['AGENTS.md'] = Join-Path $setup 'templates/AGENTS.md.template' }
    $files['.gitignore'] = Join-Path $setup 'templates/gitignore.template'
}
foreach ($name in $files.Keys) {
    $destination = Join-Path $projectDir.FullName $name
    if (Test-Path -LiteralPath $destination) {
        Write-Host "Preserving $destination"
        continue
    }
    if ($DryRun) {
        Write-Host "Would create $destination"
        continue
    }
    try {
        [IO.File]::Copy($files[$name], $destination, $false)
        Write-Host "Created $destination"
    } catch [IO.IOException] {
        if (-not (Test-Path -LiteralPath $destination -PathType Leaf)) { throw }
        Write-Host "Preserving $destination"
    }
}
