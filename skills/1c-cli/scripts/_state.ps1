# Общие функции: проект, config.json, выгрузки, журнал правок, история, карта типов.
# Подключается через dot-source:  . (Join-Path $PSScriptRoot '_state.ps1')
#
# Раскладка проекта:
#   <проект>\
#     .claude\
#       CLAUDE.md          инструкции Claude по проекту (Claude Code читает его сам)
#       1c\
#         config.json        доступы: платформа, база, пользователь, хранилища
#         history.log        журнал операций (одна строка на операцию)
#         history\           списки файлов каждой загрузки/выгрузки
#         state\<выгрузка>\  journal.txt (правки), state.json (синхронизация)
#         logs\              логи платформы
#     src\
#       cf\                  основная конфигурация
#       cfe\<Имя>\           расширения, каждое в своём каталоге
#
# Проект определяется именно по .claude\1c: просто .claude есть и в домашнем
# каталоге пользователя.

function Get-NormalizedPath([string]$path) {
    return [IO.Path]::GetFullPath($path).TrimEnd('\', '/')
}

function Get-RelPath([string]$root, [string]$path) {
    $full = Get-NormalizedPath $path
    return ($full.Substring($root.Length).TrimStart('\', '/') -replace '\\', '/')
}

# Ближайший каталог-предок (или сам), удовлетворяющий условию.
function Find-Ancestor([string]$path, [scriptblock]$test) {
    if (-not $path) { return $null }
    $p = Get-NormalizedPath $path
    $dir = if (Test-Path -LiteralPath $p -PathType Container) { $p } else { Split-Path -Parent $p }
    for ($i = 0; $i -lt 30 -and $dir; $i++) {
        if (& $test $dir) { return $dir }
        $parent = Split-Path -Parent $dir
        if (-not $parent -or $parent -eq $dir) { break }
        $dir = $parent
    }
    return $null
}

# Корень выгрузки: ближайший каталог с Configuration.xml.
function Find-DumpRoot([string]$path) {
    Find-Ancestor $path { param($d) Test-Path -LiteralPath (Join-Path $d 'Configuration.xml') -PathType Leaf }
}

# Корень проекта: ближайший каталог, в котором есть .claude\1c.
function Find-ProjectRoot([string]$path) {
    Find-Ancestor $path { param($d) Test-Path -LiteralPath (Join-Path (Join-Path $d '.claude') '1c') -PathType Container }
}

# Проект из параметра или из текущего каталога; ошибка, если не найден.
function Resolve-Project([string]$project) {
    $start = if ($project) { $project } else { (Get-Location).Path }
    $root = Find-ProjectRoot $start
    if (-not $root) {
        if ($project) { return (Get-NormalizedPath $project) }   # проект ещё не создан
        throw "Не найден проект (каталог с .claude\1c) от $start. Укажи -Project."
    }
    return $root
}

function Get-SettingsDir([string]$project) { Join-Path (Join-Path $project '.claude') '1c' }

# ---------- config.json ----------

function Get-ProjectConfig([string]$project) {
    $file = Join-Path (Get-SettingsDir $project) 'config.json'
    if (-not (Test-Path -LiteralPath $file)) { return $null }
    return (Get-Content -LiteralPath $file -Raw -Encoding UTF8 | ConvertFrom-Json)
}

function Save-ProjectConfig([string]$project, $config) {
    $dir = Get-SettingsDir $project
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    [IO.File]::WriteAllText((Join-Path $dir 'config.json'), ($config | ConvertTo-Json -Depth 10), (New-Object Text.UTF8Encoding($false)))
    $gi = Join-Path $dir '.gitignore'
    if (-not (Test-Path -LiteralPath $gi)) {
        [IO.File]::WriteAllText($gi, "# доступы, служебное состояние и логи платформы не коммитим`r`nconfig.json`r`nstate/`r`nlogs/`r`n", (New-Object Text.UTF8Encoding($false)))
    }
}

function Get-SrcDir([string]$project, $config) {
    $src = if ($config -and $config.srcDir) { $config.srcDir } else { 'src' }
    return (Join-Path $project $src)
}

# Каталог выгрузки для основной конфигурации или расширения.
function Get-DumpDir([string]$project, $config, [string]$extension) {
    $src = Get-SrcDir $project $config
    if ($extension) { return (Join-Path (Join-Path $src 'cfe') $extension) }
    return (Join-Path $src 'cf')
}

# Имена расширений проекта: из config.extensions и из каталогов src\cfe\*.
function Get-ProjectExtensions([string]$project, $config) {
    $names = New-Object System.Collections.Generic.List[string]
    if ($config -and $config.extensions) {
        foreach ($p in $config.extensions.PSObject.Properties) { if (-not $names.Contains($p.Name)) { $names.Add($p.Name) } }
    }
    $cfe = Join-Path (Get-SrcDir $project $config) 'cfe'
    if (Test-Path -LiteralPath $cfe) {
        foreach ($d in Get-ChildItem -LiteralPath $cfe -Directory) { if (-not $names.Contains($d.Name)) { $names.Add($d.Name) } }
    }
    return $names
}

# Параметры подключения для 1c.ps1 из конфигурации проекта (без хранилища).
function Get-InfobaseKey([string]$file, [string]$server) {
    if ($file)   { return 'File=' + (Get-NormalizedPath $file).ToLowerInvariant() }
    if ($server) { return 'Srvr=' + $server.ToLowerInvariant() }
    return ''
}

# ---------- CLAUDE.md проекта ----------

# Инструкции Claude по проекту — в .claude\CLAUDE.md: Claude Code читает его сам.
# Существующий файл не трогаем.
function Initialize-ProjectClaudeMd([string]$project) {
    $md = Join-Path (Join-Path $project '.claude') 'CLAUDE.md'
    if (Test-Path -LiteralPath $md) { return }
    $name = Split-Path -Leaf $project
    $text = @"
# Проект 1С: $name

## Раскладка
- ``src/cf`` — выгрузка основной конфигурации, ``src/cfe/<Имя>`` — выгрузки расширений.
- ``.claude/1c/config.json`` — подключение к базе и хранилищам. Пароли не выводить.
- ``.claude/1c/history.log`` и ``history/`` — история выгрузок и загрузок.

## Работа
- Операции с базой и хранилищем — через скилл 1c-cli.
- Файлы выгрузки правь через Edit/Write. Изменения через Bash и удаления отмечай Mark-Changed.ps1.
- Перед загрузкой в базу показывай план (Load-Changed.ps1 -DryRun).

## О конфигурации
<!-- Дополняй: что за конфигурация и версия, префикс расширений, соглашения по именованию,
     объекты, которые нельзя трогать, и т.п. -->
"@
    [IO.File]::WriteAllText($md, $text, (New-Object Text.UTF8Encoding($false)))
    Write-Host "Создан $md"
}

# ---------- состояние выгрузки ----------

# Каталог состояния выгрузки: .claude\1c\state\<путь выгрузки от проекта через _>.
function Get-StatePath([string]$project, [string]$root) {
    $name = (Get-RelPath $project $root) -replace '/', '_'
    if (-not $name) { $name = '_root' }
    Join-Path (Join-Path (Get-SettingsDir $project) 'state') $name
}

function Get-StateDir([string]$root) {
    $project = Find-ProjectRoot $root
    if (-not $project) { throw "Выгрузка $root не внутри проекта (нет .claude\1c выше)." }
    $dir = Get-StatePath $project $root
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    return $dir
}

# Дописать строку в журнал (с повтором, если файл занят параллельным хуком).
function Add-JournalEntry([string]$root, [string]$status, [string]$rel) {
    if ($rel -eq 'ConfigDumpInfo.xml' -or -not $rel) { return }
    $file = Join-Path (Get-StateDir $root) 'journal.txt'
    $bytes = [Text.Encoding]::UTF8.GetBytes("$status`t$rel`r`n")
    for ($i = 0; $i -lt 20; $i++) {
        try {
            $fs = [IO.File]::Open($file, 'Append', 'Write', 'Read')
            try { $fs.Write($bytes, 0, $bytes.Length) } finally { $fs.Close() }
            return
        } catch { Start-Sleep -Milliseconds 50 }
    }
    throw "Не удалось записать журнал $file"
}

# @{ Lines = <кол-во строк>; Items = <путь -> M|D> } (последний статус побеждает)
function Read-Journal([string]$root) {
    $file = Join-Path (Get-StateDir $root) 'journal.txt'
    $items = [ordered]@{}
    $count = 0
    if (Test-Path -LiteralPath $file) {
        foreach ($l in [IO.File]::ReadAllLines($file, [Text.Encoding]::UTF8)) {
            $count++
            $parts = $l -split "`t", 2
            if ($parts.Count -eq 2 -and $parts[1]) { $items[$parts[1]] = $parts[0] }
        }
    }
    return @{ Lines = $count; Items = $items }
}

# Удалить из журнала первые N строк; дописанные во время загрузки сохраняются.
function Clear-Journal([string]$root, [int]$lines) {
    $file = Join-Path (Get-StateDir $root) 'journal.txt'
    if (-not (Test-Path -LiteralPath $file)) { return }
    $all = [IO.File]::ReadAllLines($file, [Text.Encoding]::UTF8)
    $rest = if ($all.Count -gt $lines) { $all[$lines..($all.Count - 1)] } else { @() }
    if ($rest.Count -eq 0) { Remove-Item -LiteralPath $file -Force }
    else { [IO.File]::WriteAllLines($file, [string[]]$rest, (New-Object Text.UTF8Encoding($false))) }
}

function Read-SyncState([string]$root) {
    $file = Join-Path (Get-StateDir $root) 'state.json'
    if (Test-Path -LiteralPath $file) { return (Get-Content -LiteralPath $file -Raw -Encoding UTF8 | ConvertFrom-Json) }
    return $null
}

function Write-SyncState([string]$root, [datetime]$syncUtc, [string]$infobase, [string]$extension) {
    $utc = $syncUtc.ToUniversalTime()
    $obj = [ordered]@{
        lastSync      = $utc.ToString('o')
        lastSyncTicks = $utc.Ticks
        infobase      = $infobase
        extension     = $extension
    }
    [IO.File]::WriteAllText((Join-Path (Get-StateDir $root) 'state.json'), ($obj | ConvertTo-Json), (New-Object Text.UTF8Encoding($false)))
}

# Время синхронизации (UTC) в тиках: строковую дату PowerShell 7 сам переводит в локальную.
function Get-LastSyncUtc($state) {
    if (-not $state -or -not $state.lastSyncTicks) { return $null }
    return New-Object DateTime ([long]$state.lastSyncTicks), ([DateTimeKind]::Utc)
}

# ---------- история операций ----------

# Строка в .claude\1c\history.log; при наличии списка файлов — детали в history\.
function Write-History([string]$project, [string]$operation, [string]$target, [string]$result, [string[]]$files, [string]$note) {
    $dir = Get-SettingsDir $project
    $now = Get-Date
    $detail = ''
    if ($files -and $files.Count) {
        $hdir = Join-Path $dir 'history'
        New-Item -ItemType Directory -Force -Path $hdir | Out-Null
        $safeTarget = $target -replace '[\\/:*?"<>|\s]', '_'
        $detail = '{0}_{1}_{2}.txt' -f $now.ToString('yyyyMMdd-HHmmss'), $operation, $safeTarget
        [IO.File]::WriteAllLines((Join-Path $hdir $detail), [string[]]$files, (New-Object Text.UTF8Encoding($false)))
        $detail = "history/$detail"
    }
    $line = "{0}`t{1}`t{2}`t{3}`tфайлов={4}`t{5}`t{6}" -f $now.ToString('yyyy-MM-dd HH:mm:ss'), $operation, $target, $result,
        $(if ($files) { $files.Count } else { 0 }), $note, $detail
    $bytes = [Text.Encoding]::UTF8.GetBytes($line.TrimEnd("`t") + "`r`n")
    $fs = [IO.File]::Open((Join-Path $dir 'history.log'), 'Append', 'Write', 'Read')
    try { $fs.Write($bytes, 0, $bytes.Length) } finally { $fs.Close() }
}

# ---------- карта типов метаданных ----------

$script:OneCTypes = @{
    Catalogs = @('Справочник', 'Catalog'); Documents = @('Документ', 'Document')
    CommonModules = @('ОбщийМодуль', 'CommonModule'); DataProcessors = @('Обработка', 'DataProcessor')
    Reports = @('Отчет', 'Report'); InformationRegisters = @('РегистрСведений', 'InformationRegister')
    AccumulationRegisters = @('РегистрНакопления', 'AccumulationRegister')
    AccountingRegisters = @('РегистрБухгалтерии', 'AccountingRegister')
    CalculationRegisters = @('РегистрРасчета', 'CalculationRegister')
    ChartsOfCharacteristicTypes = @('ПланВидовХарактеристик', 'ChartOfCharacteristicTypes')
    ChartsOfAccounts = @('ПланСчетов', 'ChartOfAccounts')
    ChartsOfCalculationTypes = @('ПланВидовРасчета', 'ChartOfCalculationTypes')
    BusinessProcesses = @('БизнесПроцесс', 'BusinessProcess'); Tasks = @('Задача', 'Task')
    Enums = @('Перечисление', 'Enum'); Constants = @('Константа', 'Constant')
    CommonForms = @('ОбщаяФорма', 'CommonForm'); CommonTemplates = @('ОбщийМакет', 'CommonTemplate')
    CommonPictures = @('ОбщаяКартинка', 'CommonPicture'); CommonCommands = @('ОбщаяКоманда', 'CommonCommand')
    CommonAttributes = @('ОбщийРеквизит', 'CommonAttribute'); Roles = @('Роль', 'Role')
    Subsystems = @('Подсистема', 'Subsystem'); ExchangePlans = @('ПланОбмена', 'ExchangePlan')
    FilterCriteria = @('КритерийОтбора', 'FilterCriterion')
    EventSubscriptions = @('ПодпискаНаСобытие', 'EventSubscription')
    ScheduledJobs = @('РегламентноеЗадание', 'ScheduledJob')
    SessionParameters = @('ПараметрСеанса', 'SessionParameter')
    FunctionalOptions = @('ФункциональнаяОпция', 'FunctionalOption')
    FunctionalOptionsParameters = @('ПараметрФункциональныхОпций', 'FunctionalOptionsParameter')
    DefinedTypes = @('ОпределяемыйТип', 'DefinedType'); SettingsStorages = @('ХранилищеНастроек', 'SettingsStorage')
    XDTOPackages = @('ПакетXDTO', 'XDTOPackage'); WebServices = @('WebСервис', 'WebService')
    HTTPServices = @('HTTPСервис', 'HTTPService'); WSReferences = @('WSСсылка', 'WSReference')
    Styles = @('Стиль', 'Style'); StyleItems = @('ЭлементСтиля', 'StyleItem'); Languages = @('Язык', 'Language')
    DocumentJournals = @('ЖурналДокументов', 'DocumentJournal')
    DocumentNumerators = @('НумераторДокументов', 'DocumentNumerator')
    Sequences = @('Последовательность', 'Sequence'); CommandGroups = @('ГруппаКоманд', 'CommandGroup')
    ExternalDataSources = @('ВнешнийИсточникДанных', 'ExternalDataSource')
    Bots = @('Бот', 'Bot'); IntegrationServices = @('СервисИнтеграции', 'IntegrationService')
}

# Путь внутри выгрузки -> объект верхнего уровня: @{ Ru='Справочник.X'; En='Catalog.X' } или $null
function Get-TopObject([string]$rel) {
    $s = $rel -split '/'
    if ($s.Count -lt 2 -or -not $script:OneCTypes.ContainsKey($s[0])) { return $null }
    $name = $s[1] -replace '\.xml$', ''
    $t = $script:OneCTypes[$s[0]]
    return @{ Ru = "$($t[0]).$name"; En = "$($t[1]).$name" }
}
