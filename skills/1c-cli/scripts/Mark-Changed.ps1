<#
.SYNOPSIS
  Вручную отметить файлы выгрузки как изменённые или удалённые.
  Нужно, когда файлы меняются не через Edit/Write (Bash, sed, скрипты, удаление).

.EXAMPLE
  .\Mark-Changed.ps1 D:\work\erp\src\cf\CommonModules\Общий\Ext\Module.bsl
.EXAMPLE
  .\Mark-Changed.ps1 -Deleted D:\work\erp\src\cf\Catalogs\Старый.xml
.EXAMPLE
  # все файлы выгрузки, изменённые после последней синхронизации (по дате изменения)
  .\Mark-Changed.ps1 -SinceLastSync -Extension Доработки
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0, ValueFromRemainingArguments = $true)] [string[]]$Paths,
    [switch]$Deleted,
    [switch]$SinceLastSync,
    [string]$Project,
    [string]$Extension
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
. (Join-Path $PSScriptRoot '_state.ps1')

$status = if ($Deleted) { 'D' } else { 'M' }
$n = 0

if ($SinceLastSync) {
    $projectRoot = Resolve-Project $Project
    $root = Get-NormalizedPath (Get-DumpDir $projectRoot (Get-ProjectConfig $projectRoot) $Extension)
    $since = Get-LastSyncUtc (Read-SyncState $root)
    if (-not $since) { throw 'Выгрузка ещё ни разу не синхронизировалась — нужна полная загрузка или выгрузка.' }
    foreach ($f in ([IO.DirectoryInfo]$root).EnumerateFiles('*', 'AllDirectories')) {
        if ($f.LastWriteTimeUtc -gt $since) { Add-JournalEntry $root 'M' (Get-RelPath $root $f.FullName); $n++ }
    }
} else {
    foreach ($p in $Paths) {
        $abs = if ([IO.Path]::IsPathRooted($p)) { $p } else { Join-Path (Get-Location).Path $p }
        $root = Find-DumpRoot $abs
        if (-not $root -or -not (Find-ProjectRoot $root)) { Write-Warning "Не внутри выгрузки проекта: $abs"; continue }
        Add-JournalEntry $root $status (Get-RelPath $root $abs); $n++
    }
}
Write-Host "Отмечено файлов: $n"
