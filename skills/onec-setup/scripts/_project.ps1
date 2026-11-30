function Test-Project {
    $projectGuide = Join-Path $projectRoot 'AGENTS.md'
    if ($Assistant -eq 'Claude Code' -and -not (Test-Path -LiteralPath $projectGuide -PathType Leaf)) {
        foreach ($candidate in 'CLAUDE.md', '.claude/CLAUDE.md') {
            if (Test-Path -LiteralPath (Join-Path $projectRoot $candidate) -PathType Leaf) {
                $projectGuide = Join-Path $projectRoot $candidate
                break
            }
        }
    }
    Test-SetupFile 'Инструкции проекта (AGENTS.md / CLAUDE.md)' $projectGuide 'Предложи шаблон проекта, учитывая уже действующие инструкции.'
    if ($Assistant -eq 'Cursor') {
        Test-SetupFile 'Исключения Cursor (.cursorignore)' (Join-Path $projectRoot '.cursorignore') 'Сверь глобальные правила и .gitignore; при необходимости добавь исключения из шаблона.'
    }
    Test-SetupFile 'Исключения Git (.gitignore)' (Join-Path $projectRoot '.gitignore') 'Сверь локальные и глобальные исключения Git и при необходимости добавь шаблон.'
    if ($Assistant -eq 'Claude Code') {
        New-Check 'Исключения чтения Claude Code' 'Не проверено' 'Действующие permissions.deny зависят от уровней настроек и политик.' 'Проверь /permissions по справке Claude Code.'
    }

    $settings = Get-SettingsDir $projectRoot
    $result = Read-SetupJson (Join-Path $settings 'config.json')
    $config = $result.Data
    if ($result.Status -eq 'Исправно') {
        New-Check 'Конфигурация DevKit' 'Исправно' 'JSON читается. Значения подключения скрыты.'
    } else {
        New-Check 'Конфигурация DevKit' $result.Status 'Не удалось прочитать настройки проекта.' 'Создай или исправь .claude/1c/config.json по справке 1c-cli. Введи учётные данные локально.'
    }

    $baseKey = $null
    if (-not $config) {
        New-Check 'Настройки ИБ и хранилища' 'Не проверено' 'Конфигурация проекта недоступна.' 'Восстанови конфигурацию DevKit.'
    } else {
        $base = $config.infobase
        if ([bool]$base.file -xor [bool]$base.server) {
            try { $baseKey = Get-InfobaseKey $base.file $base.server } catch { }
        }
        if ($baseKey) {
            New-Check 'Настройки ИБ' 'Исправно' 'Задана одна цель. Доступ и авторизация не проверялись.'
        } else {
            New-Check 'Настройки ИБ' 'Некорректно' 'Не определена однозначная цель.' 'Заполни только infobase.file или infobase.server.'
        }
        Test-SetupRepository 'Хранилище основной конфигурации' $config.repository
    }

    if ($result.Status -ne 'Исправно' -and $result.Status -ne 'Отсутствует') {
        New-Check 'Выгрузка и синхронизация' 'Не проверено' 'Корень выгрузок нельзя определить по текущей конфигурации.' 'Восстанови конфигурацию DevKit.'
        return
    }
    $src = Get-NormalizedPath (Get-SrcDir $projectRoot $config)
    if (-not $src.StartsWith($projectRoot.TrimEnd('\','/') + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
        New-Check 'Выгрузка и синхронизация' 'Некорректно' 'Корень выгрузок выходит за пределы проекта.' 'Проверь srcDir.'
        return
    }
    Test-SetupDump 'Основная конфигурация' '' $config $baseKey
    foreach ($extension in Get-ProjectExtensions $projectRoot $config) {
        if ($extension -match '^[^\\/:\x00-\x1f]+$' -and $extension -notin '.', '..') {
            $extensionSettings = if ($config.extensions) { $config.extensions.PSObject.Properties[$extension] }
            Test-SetupRepository "Хранилище расширения $extension" $extensionSettings.Value.repository
            Test-SetupDump "Расширение $extension" $extension $config $baseKey
        } else {
            New-Check 'Расширение DevKit' 'Некорректно' 'Имя расширения не является именем каталога.' 'Проверь ключи extensions.'
        }
    }
}

function Test-SetupRepository([string]$Component, $Repository) {
    if ($Repository.path -is [string] -and -not [string]::IsNullOrWhiteSpace($Repository.path)) {
        New-Check $Component 'Исправно' 'Цель задана. Доступ и авторизация не проверялись.'
    } elseif ($Repository.user -or $Repository.password -or $Repository.path) {
        New-Check $Component 'Некорректно' 'Настройки хранилища неполные.' 'Проверь поле path и учётные данные локально.'
    } else {
        New-Check $Component 'Отсутствует' 'Хранилище необязательно.' 'Задай хранилище, только если проект его использует.'
    }
}

function Test-SetupDump([string]$Label, [string]$Extension, $Config, [string]$BaseKey) {
    $dump = Get-NormalizedPath (Get-DumpDir $projectRoot $Config $Extension)
    $metadata = Join-Path $dump 'Configuration.xml'
    Test-SetupFile "$Label / выгрузка" $metadata 'Выгрузи конфигурацию или расширение после согласования ИБ и назначения.'
    if (-not (Test-Path -LiteralPath $metadata -PathType Leaf)) {
        New-Check "$Label / состояние и журнал" 'Не проверено' 'Нет файловой выгрузки.' 'Повтори после выгрузки.'
        return
    }
    $dumpInfo = Join-Path $dump 'ConfigDumpInfo.xml'
    if (Test-Path -LiteralPath $dumpInfo -PathType Leaf) {
        try {
            $reader = [Xml.XmlReader]::Create($dumpInfo)
            try {
                if ($reader.MoveToContent() -ne [Xml.XmlNodeType]::Element -or $reader.LocalName -ne 'ConfigDumpInfo') { throw 'Invalid element' }
                while ($reader.Read()) { }
            } finally { $reader.Dispose() }
            New-Check "$Label / ConfigDumpInfo.xml" 'Исправно' 'XML читается.'
        } catch {
            New-Check "$Label / ConfigDumpInfo.xml" 'Некорректно' 'Ожидаемый XML не читается.' 'Восстанови файл штатной выгрузкой Конфигуратора.'
        }
    } else {
        Test-SetupFile "$Label / ConfigDumpInfo.xml" $dumpInfo 'Восстанови файл штатной выгрузкой Конфигуратора.'
    }

    # Read paths without using Get-StateDir, which creates the directory.
    $stateRoot = Get-StatePath $projectRoot $dump
    $state = Read-SetupJson (Join-Path $stateRoot 'state.json')
    $ticks = 0L
    if ($state.Status -eq 'Исправно') {
        if (-not [long]::TryParse([string]$state.Data.lastSyncTicks, [ref]$ticks) -or
            $ticks -le 0 -or $ticks -gt [datetime]::MaxValue.Ticks -or -not $state.Data.infobase) {
            $state.Status = 'Некорректно'
        } elseif (-not $BaseKey) {
            $state.Status = 'Не проверено'
        } elseif ($state.Data.infobase -ne $BaseKey -or [string]$state.Data.extension -ne $Extension) {
            $state.Status = 'Некорректно'
        }
    }
    if ($state.Status -eq 'Исправно') {
        New-Check "$Label / синхронизация" 'Исправно' 'Контрольная точка соответствует цели из конфигурации.'
    } else {
        New-Check "$Label / синхронизация" $state.Status 'Связь контрольной точки с текущей целью не подтверждена.' 'Сверь ИБ и расширение и восстанови состояние штатной выгрузкой.'
    }
    $journal = Join-Path $stateRoot 'journal.txt'
    if (-not (Test-Path -LiteralPath $journal)) {
        New-Check "$Label / журнал" 'Исправно' 'Журнал ещё не создан. Это штатно до первой записи.'
        return
    }
    try {
        $invalid = [IO.File]::ReadLines($journal) | Where-Object { $_ -notmatch '^[MD]\t[^\t]+$' } | Select-Object -First 1
        if ($null -ne $invalid) {
            New-Check "$Label / журнал" 'Некорректно' 'Обнаружена строка вне формата журнала.' 'Сверь изменения и восстанови журнал через Mark-Changed.ps1.'
        } else {
            New-Check "$Label / журнал" 'Исправно' 'Строки журнала читаются. Полноту правок проверь через Get-Changes.ps1.'
        }
    } catch {
        New-Check "$Label / журнал" 'Не проверено' 'Журнал недоступен.' 'Проверь доступ к файлу и повтори диагностику.'
    }
}
