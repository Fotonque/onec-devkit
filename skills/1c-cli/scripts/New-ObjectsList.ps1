<#
.SYNOPSIS
  Формирует XML-список объектов для -objects команд хранилища
  (ConfigurationRepositoryLock / UnLock / Commit / UpdateCfg).

.DESCRIPTION
  Источники (можно сочетать):
    -Names        полные имена: 'Справочник.Номенклатура', 'Документ.Заказ.Форма.ФормаДокумента'
    -Paths        пути внутри выгрузки (или с конвейера), напр. 'Catalogs/Номенклатура/Ext/ObjectModule.bsl'
    -FromJournal  объекты из журнала правок выгрузки проекта (то, что ещё не загружено в базу);
                  основная конфигурация или расширение -Extension

.EXAMPLE
  .\New-ObjectsList.ps1 -Names 'Справочник.Номенклатура','ОбщийМодуль.ОбщегоНазначения' -Out list.xml
.EXAMPLE
  # захватить в хранилище всё, что сейчас правится в файлах
  .\New-ObjectsList.ps1 -FromJournal -Out list.xml
.EXAMPLE
  .\New-ObjectsList.ps1 -Project D:\work\erp -Extension Доработки -FromJournal -Out list.xml
#>
[CmdletBinding()]
param(
    [string[]]$Names,
    [Parameter(ValueFromPipeline)] [string[]]$Paths,
    [string]$Project,
    [string]$Extension,
    [switch]$FromJournal,
    [string]$StripPrefix,
    [switch]$IncludeConfiguration,
    [switch]$NoChildren,
    [Parameter(Mandatory)] [string]$Out
)
begin {
    $ErrorActionPreference = 'Stop'
    [Console]::OutputEncoding = [Text.Encoding]::UTF8
    . (Join-Path $PSScriptRoot '_state.ps1')
    $sub = @{ Forms = 'Форма'; Templates = 'Макет'; Commands = 'Команда' }
    $set = New-Object System.Collections.Generic.HashSet[string]
    $needRoot = [bool]$IncludeConfiguration
    if ($Names) { $Names | ForEach-Object { [void]$set.Add($_) } }

    function Add-FromPath([string]$p) {
        $rel = $p -replace '\\', '/'
        if ($StripPrefix -and $rel.StartsWith($StripPrefix)) { $rel = $rel.Substring($StripPrefix.Length) }
        if ($rel -eq 'Configuration.xml' -or $rel -like 'Ext/*') { $script:needRoot = $true; return }
        $obj = Get-TopObject $rel
        if (-not $obj) { return }
        $full = $obj.Ru
        $s = $rel -split '/'
        if ($s.Count -ge 4 -and $sub.ContainsKey($s[2])) {
            $full += ".$($sub[$s[2]]).$($s[3] -replace '\.xml$', '')"
        }
        [void]$set.Add($full)
    }

    if ($FromJournal) {
        $projectRoot = Resolve-Project $Project
        $root = Get-NormalizedPath (Get-DumpDir $projectRoot (Get-ProjectConfig $projectRoot) $Extension)
        if (-not (Test-Path -LiteralPath (Join-Path $root 'Configuration.xml'))) { throw "$root — нет выгрузки." }
        foreach ($k in (Read-Journal $root).Items.Keys) { Add-FromPath $k }
    }
}
process {
    foreach ($p in $Paths) { if ($p) { Add-FromPath $p } }
}
end {
    # если объект берётся целиком — его подчинённые отдельно не нужны
    $all = @($set)
    $final = @($all | Where-Object { $x = $_; -not ($all | Where-Object { $_ -ne $x -and $x.StartsWith("$_.") }) } | Sort-Object)
    $child = if ($NoChildren) { 'false' } else { 'true' }
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.AppendLine('<?xml version="1.0" encoding="UTF-8"?>')
    [void]$sb.AppendLine('<Objects xmlns="http://v8.1c.ru/8.3/config/objects" version="1.0">')
    if ($needRoot) { [void]$sb.AppendLine('  <Configuration includeChildObjects="false"/>') }
    foreach ($n in $final) {
        $esc = [Security.SecurityElement]::Escape($n)
        [void]$sb.AppendLine("  <Object fullName=`"$esc`" includeChildObjects=`"$child`"/>")
    }
    [void]$sb.AppendLine('</Objects>')
    [IO.File]::WriteAllText($Out, $sb.ToString(), (New-Object Text.UTF8Encoding($true)))
    Write-Host "Объектов: $($final.Count)$(if ($needRoot) { ' + корень конфигурации' }) → $Out"
    $final | ForEach-Object { Write-Host "  $_" }
}
