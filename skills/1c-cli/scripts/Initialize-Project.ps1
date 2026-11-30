[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Project,
    [ValidateSet('Cursor')][string]$Profile,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
if ($Profile -ne 'Cursor') { return }

$projectDir = Get-Item -LiteralPath $Project
if ($projectDir -isnot [IO.DirectoryInfo]) { throw 'Project must be an existing directory.' }
$destination = Join-Path $projectDir.FullName '.cursorignore'
if (Test-Path -LiteralPath $destination) {
    Write-Host "Preserving $destination"
    return
}
if ($DryRun) {
    Write-Host "Would create $destination"
    return
}

$template = Join-Path (Split-Path -Parent $PSScriptRoot) 'templates/cursorignore.template'
try {
    [IO.File]::Copy($template, $destination, $false)
} catch [IO.IOException] {
    if (-not (Test-Path -LiteralPath $destination -PathType Leaf)) { throw }
    Write-Host "Preserving $destination"
    return
}
Write-Host "Created $destination"
