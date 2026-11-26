$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$OutputRoot = Join-Path $ProjectRoot "extension"
$DslPath = Join-Path $ProjectRoot "extension.structure.1cdsl"
$BuilderPath = Join-Path $ProjectRoot "build_configuration_xml.py"
$BaseConfigPath = "C:\Users\rii\Documents\project_antifraud\custom_system\config"

$ResolvedProject = (Resolve-Path -LiteralPath $ProjectRoot).Path
if (-not (Test-Path -LiteralPath $OutputRoot)) {
    New-Item -ItemType Directory -Path $OutputRoot | Out-Null
}
$ResolvedOutput = (Resolve-Path -LiteralPath $OutputRoot).Path

if (-not $ResolvedOutput.StartsWith($ResolvedProject, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to clean output outside project: $ResolvedOutput"
}
if ((Split-Path -Leaf $ResolvedOutput) -ne "extension") {
    throw "Refusing to clean unexpected output directory: $ResolvedOutput"
}

Get-ChildItem -LiteralPath $ResolvedOutput -Force | Remove-Item -Recurse -Force

python $BuilderPath $DslPath $ResolvedOutput --base-config $BaseConfigPath
