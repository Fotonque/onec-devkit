<#
.SYNOPSIS
  Состояние выгрузок проекта: когда и с какой базой синхронизировались, что лежит
  в журнале правок, какие файлы изменены после синхронизации, но в журнал не попали.
  Без -Extension показывает основную конфигурацию и все расширения.
#>
[CmdletBinding()]
param(
    [string]$Project,
    [string]$Extension,
    [switch]$NoScan
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
. (Join-Path $PSScriptRoot '_state.ps1')

$projectRoot = Resolve-Project $Project
$config = Get-ProjectConfig $projectRoot
$targets = if ($Extension) { @($Extension) } else { @('') + @(Get-ProjectExtensions $projectRoot $config) }

Write-Host "Проект: $projectRoot"
if ($config -and $config.infobase) {
    $ib = $config.infobase
    Write-Host ("База:   {0} (пользователь {1})" -f $(if ($ib.file) { $ib.file } else { $ib.server }), $ib.user)
}

foreach ($t in $targets) {
    $root = Get-NormalizedPath (Get-DumpDir $projectRoot $config $t)
    $name = if ($t) { "cfe/$t" } else { 'cf' }
    Write-Host ''
    Write-Host "== $name  ($root)"
    if (-not (Test-Path -LiteralPath (Join-Path $root 'Configuration.xml'))) { Write-Host '   выгрузки нет'; continue }

    $st = Read-SyncState $root
    $j = Read-Journal $root
    if ($st) { Write-Host "   синхронизация: $($st.lastSync)" } else { Write-Host '   синхронизация: ни разу' }
    Write-Host "   журнал: $($j.Items.Count) файл(ов)"
    foreach ($k in $j.Items.Keys) { Write-Host "     $($j.Items[$k])  $k" }

    $since = Get-LastSyncUtc $st
    if ($since -and -not $NoScan) {
        $extra = @(foreach ($f in ([IO.DirectoryInfo]$root).EnumerateFiles('*', 'AllDirectories')) {
            if ($f.LastWriteTimeUtc -gt $since) {
                $rel = Get-RelPath $root $f.FullName
                if ($rel -ne 'ConfigDumpInfo.xml' -and -not $j.Items.Contains($rel)) { $rel }
            }
        })
        if ($extra.Count) {
            Write-Host "   изменены после синхронизации, но не в журнале: $($extra.Count)"
            $extra | Select-Object -First 30 | ForEach-Object { Write-Host "     ?  $_" }
        }
    }
}
