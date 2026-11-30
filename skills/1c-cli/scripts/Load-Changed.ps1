<#
.SYNOPSIS
  Загрузка выгрузки проекта в базу 1С — только изменённые объекты.

.DESCRIPTION
  Цель: <проект>\src\cf (по умолчанию) или <проект>\src\cfe\<Имя> (-Extension).
  -All — сначала основная конфигурация, потом все расширения.
  Подключение — из .claude\1c\config.json.

  Источник изменений — журнал правок (его ведёт хук плагина на Edit/Write и
  Mark-Changed.ps1). Дополнительно:
   * страховка: файлы, изменённые после последней синхронизации, но не попавшие
     в журнал, — остановка с кодом 2, пока не передан -IncludeExtra или -IgnoreExtra;
   * конфликты: /DumpConfigToFiles -getChanges показывает, что изменено в базе
     мимо выгрузки; если там объекты из журнала — остановка с кодом 3 (до -Force).

  Полная загрузка, если: -Full; выгрузка ещё не синхронизировалась; последняя
  синхронизация была с другой базой; в журнале есть удаления.

  Каждая загрузка пишется в .claude\1c\history.log, список файлов — в history\.

  Коды выхода: 0 — успех или нечего грузить, 1 — ошибка, 2 — правки вне журнала,
  3 — конфликт с базой.

.EXAMPLE
  .\Load-Changed.ps1 -DryRun
.EXAMPLE
  .\Load-Changed.ps1 -Extension Доработки -UpdateDB
.EXAMPLE
  .\Load-Changed.ps1 -Project D:\work\erp -All -UpdateDB
#>
[CmdletBinding()]
param(
    [string]$Project,
    [string]$Extension,
    [switch]$All,
    [switch]$UpdateDB,
    [switch]$Dynamic,
    [switch]$Full,
    [switch]$IncludeExtra,
    [switch]$IgnoreExtra,
    [switch]$SkipConflictCheck,
    [switch]$Force,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
. (Join-Path $PSScriptRoot '_state.ps1')

$projectRoot = Resolve-Project $Project
$config = Get-ProjectConfig $projectRoot
if (-not $config) { throw "Нет $projectRoot\.claude\1c\config.json — сначала выгрузи конфигурацию (Dump-Config.ps1)." }

if ($All) {
    foreach ($t in (@('') + @(Get-ProjectExtensions $projectRoot $config))) {
        $a = @{ Project = $projectRoot }
        if ($t) { $a.Extension = $t }
        foreach ($sw in 'UpdateDB', 'Dynamic', 'Full', 'IncludeExtra', 'IgnoreExtra', 'SkipConflictCheck', 'Force', 'DryRun') {
            if ((Get-Variable $sw -ValueOnly).IsPresent) { $a[$sw] = $true }
        }
        & $PSCommandPath @a
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    exit 0
}

$root = Get-NormalizedPath (Get-DumpDir $projectRoot $config $Extension)
if (-not (Test-Path -LiteralPath (Join-Path $root 'Configuration.xml'))) {
    throw "$root — нет выгрузки (Configuration.xml). Сначала Dump-Config.ps1."
}
$targetName = if ($Extension) { "cfe/$Extension" } else { 'cf' }
$wrapper = Join-Path $PSScriptRoot '1c.ps1'
$ibKey = Get-InfobaseKey $config.infobase.file $config.infobase.server

$state   = Read-SyncState $root
$journal = Read-Journal $root
$startUtc = (Get-Date).ToUniversalTime()

# ---------- полная или частичная ----------
$reason = $null
if ($Full) { $reason = 'запрошена полная загрузка (-Full)' }
elseif (-not $state -or -not (Get-LastSyncUtc $state)) {
    throw 'Нет контрольной точки синхронизации. Сверь выгрузку и выполни Dump-Config.ps1 либо явно запланируй полную загрузку с -Full.'
}
elseif ($state.infobase -ne $ibKey -or [string]$state.extension -ne [string]$Extension) {
    throw 'Контрольная точка относится к другой ИБ или расширению. Сверь цель и выполни Dump-Config.ps1 либо явно запланируй полную загрузку с -Full.'
}
else {
    $deleted = @($journal.Items.Keys | Where-Object { $journal.Items[$_] -eq 'D' })
    if ($deleted.Count) { $reason = "в журнале есть удаления: $($deleted -join ', ')" }
}

$changed = New-Object System.Collections.Generic.List[string]
if (-not $reason) {
    foreach ($k in $journal.Items.Keys) { $changed.Add($k) }

    # ---------- страховка по дате изменения ----------
    if (-not $IgnoreExtra) {
        $since = Get-LastSyncUtc $state
        $extra = New-Object System.Collections.Generic.List[string]
        foreach ($f in ([IO.DirectoryInfo]$root).EnumerateFiles('*', 'AllDirectories')) {
            if ($f.LastWriteTimeUtc -le $since) { continue }
            $rel = Get-RelPath $root $f.FullName
            if ($rel -eq 'ConfigDumpInfo.xml' -or $journal.Items.Contains($rel)) { continue }
            $extra.Add($rel)
        }
        if ($extra.Count) {
            if ($IncludeExtra) {
                foreach ($e in $extra) { $changed.Add($e) }
                Write-Host "[$targetName] Добавлено файлов, изменённых вне журнала: $($extra.Count)"
            } else {
                Write-Host "[$targetName] Найдены файлы, изменённые после синхронизации, но не отмеченные в журнале ($($extra.Count)):"
                $extra | Select-Object -First 50 | ForEach-Object { Write-Host "  ?  $_" }
                if ($extra.Count -gt 50) { Write-Host "  ... и ещё $($extra.Count - 50)" }
                Write-Host 'Повтори с -IncludeExtra (загрузить их тоже) или -IgnoreExtra (пропустить).'
                exit 2
            }
        }
    }

    if ($changed.Count -eq 0) {
        Write-Host "[$targetName] Изменений нет (последняя синхронизация $($state.lastSync))."
        exit 0
    }
}

# ---------- список файлов для частичной загрузки ----------
$list = New-Object System.Collections.Generic.HashSet[string]
$objects = @{}   # Ru -> En, для проверки конфликтов
if (-not $reason) {
    $dumpInfoPath = Join-Path $root 'ConfigDumpInfo.xml'
    $dumpInfo = if (Test-Path -LiteralPath $dumpInfoPath) { [IO.File]::ReadAllText($dumpInfoPath) } else { $null }

    foreach ($rel in $changed) {
        if (Test-Path -LiteralPath (Join-Path $root $rel) -PathType Leaf) { [void]$list.Add($rel) }
        if ($rel -eq 'Configuration.xml' -or $rel -like 'Ext/*') { continue }

        $obj = Get-TopObject $rel
        if ($obj) { $objects[$obj.Ru] = $obj.En }

        $segs = $rel -split '/'
        # новый объект верхнего уровня -> Configuration.xml (состав конфигурации)
        if ($segs.Count -eq 2 -and $rel.EndsWith('.xml') -and $obj) {
            if (-not $dumpInfo -or -not $dumpInfo.Contains("name=`"$($obj.En)`"")) {
                [void]$list.Add('Configuration.xml')
            }
        }
        # все предки, у которых есть <каталог>.xml (объект, форма, макет, команда)
        $nearestOwner = $null
        for ($i = $segs.Count - 1; $i -ge 2; $i--) {
            $dirRel = ($segs[0..($i - 1)] -join '/')
            if (Test-Path -LiteralPath (Join-Path $root "$dirRel.xml") -PathType Leaf) {
                [void]$list.Add("$dirRel.xml")
                if (-not $nearestOwner) { $nearestOwner = $dirRel }
            }
        }
        # файл формы/макета -> все файлы этого владельца
        if ($nearestOwner -and ($nearestOwner -split '/').Count -gt 2) {
            foreach ($f in ([IO.DirectoryInfo](Join-Path $root $nearestOwner)).EnumerateFiles('*', 'AllDirectories')) {
                [void]$list.Add((Get-RelPath $root $f.FullName))
            }
        }
    }
}

$targetTitle = if ($Extension) { "расширение «$Extension»" } else { 'основную конфигурацию' }
if ($reason) {
    Write-Host "[$targetName] ПОЛНАЯ загрузка в $targetTitle. Причина: $reason"
} else {
    Write-Host "[$targetName] Частичная загрузка в $targetTitle. Изменено: $($changed.Count), к загрузке файлов: $($list.Count)"
    $list | Sort-Object | ForEach-Object { Write-Host "  $_" }
}

# ---------- проверка конфликтов с базой ----------
if (-not $reason -and -not $SkipConflictCheck -and $objects.Count) {
    if (-not (Test-Path -LiteralPath (Join-Path $root 'ConfigDumpInfo.xml'))) {
        Write-Warning 'Нет ConfigDumpInfo.xml — проверка конфликтов с базой пропущена.'
    } else {
        $changesFile = Join-Path ([IO.Path]::GetTempPath()) ("1c-getchanges-{0}.txt" -f (Get-Date -Format 'yyyyMMddHHmmssfff'))
        $cmd = @('/DumpConfigToFiles', $root, '-getChanges', $changesFile)
        if ($Extension) { $cmd += @('-Extension', $Extension) }
        Write-Host 'Проверяю изменения в базе (-getChanges)...'
        & $wrapper -Project $projectRoot @cmd | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Warning 'Не удалось получить изменения базы — проверка конфликтов пропущена (лог в .claude\1c\logs).'
        } elseif (Test-Path -LiteralPath $changesFile) {
            $baseLines = @([IO.File]::ReadAllLines($changesFile) | Where-Object { $_.Trim() })
            if ($baseLines.Count) {
                $conflicts = foreach ($ru in $objects.Keys) {
                    $pat = '(?<![\w])(' + [regex]::Escape($ru) + '|' + [regex]::Escape($objects[$ru]) + ')(?![\w])'
                    if ($baseLines | Where-Object { $_ -match $pat }) { $ru }
                }
                Write-Host "В базе изменено мимо выгрузки ($($baseLines.Count) строк):"
                $baseLines | Select-Object -First 30 | ForEach-Object { Write-Host "  base: $_" }
                if ($conflicts) {
                    Write-Host 'КОНФЛИКТ — эти объекты изменены и в файлах, и в базе:'
                    $conflicts | ForEach-Object { Write-Host "  !  $_" }
                    if (-not $Force) {
                        Write-Host 'Загрузка перезапишет изменения в базе. Повтори с -Force, если это допустимо.'
                        exit 3
                    }
                } else {
                    Write-Host 'Пересечений с загружаемыми объектами нет. Изменения базы останутся; выгрузи их позже (Dump-Config.ps1).'
                }
            }
        }
    }
}

if ($DryRun) { Write-Host '(DryRun — ничего не загружено)'; exit 0 }

# ---------- загрузка ----------
$cmd = @('/LoadConfigFromFiles', $root, '-Format', 'Hierarchical')
if ($Extension) { $cmd += @('-Extension', $Extension) }
$sorted = @($list | Sort-Object)
if (-not $reason) {
    $listFile = Join-Path ([IO.Path]::GetTempPath()) ("1c-list-{0}.txt" -f (Get-Date -Format 'yyyyMMddHHmmssfff'))
    [IO.File]::WriteAllText($listFile, (($sorted | ForEach-Object { $_ -replace '/', '\' }) -join "`r`n"), (New-Object Text.UTF8Encoding($true)))
    $cmd += @('-listFile', $listFile, '-partial')
}
$cmd += '-updateConfigDumpInfo'

$op = if ($reason) { 'load-full' } else { 'load' }
$histFiles = if ($reason) { @() } else { $sorted }
& $wrapper -Project $projectRoot -ShowCommand @cmd
if ($LASTEXITCODE -ne 0) {
    Write-History $projectRoot $op $targetName 'error' $histFiles $(if ($reason) { $reason } else { '' })
    Write-Error "[$targetName] Загрузка не выполнена, журнал не тронут."
    exit 1
}
Write-History $projectRoot $op $targetName 'ok' $histFiles $(if ($reason) { $reason } else { '' })

# конфигурация загружена — фиксируем синхронизацию до обновления БД
Clear-Journal $root $journal.Lines
Write-SyncState $root $startUtc $ibKey $Extension

if ($UpdateDB) {
    $upd = @('/UpdateDBCfg')
    if ($Dynamic) { $upd += '-Dynamic+' }
    if ($Extension) { $upd += @('-Extension', $Extension) }
    & $wrapper -Project $projectRoot -ShowCommand @upd
    $ok = ($LASTEXITCODE -eq 0)
    Write-History $projectRoot 'updatedb' $targetName $(if ($ok) { 'ok' } else { 'error' }) $null ''
    if (-not $ok) {
        Write-Error "[$targetName] Конфигурация загружена, но /UpdateDBCfg не выполнен. Повтори только обновление БД (1c.ps1 /UpdateDBCfg)."
        exit 1
    }
}
Write-Host "[$targetName] Готово."
