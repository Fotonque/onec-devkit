<#
.SYNOPSIS
  Выгрузка основной конфигурации или расширения проекта в XML
  (по умолчанию инкрементально — только изменённое в базе).

.DESCRIPTION
  Куда: <проект>\src\cf (конфигурация) или <проект>\src\cfe\<Имя> (расширение).
  Подключение — из <проект>\.claude\1c\config.json.

  Первая выгрузка создаёт .claude\1c\config.json из переданных параметров
  (-File/-Server, -User, -Password, -Platform, -Repo, -RepoUser, -RepoPassword).
  Если config.json уже есть, переданные параметры обновляют его.

  * Инкрементально (/DumpConfigToFiles -update -force), если в каталоге есть
    ConfigDumpInfo.xml; иначе полная выгрузка с очисткой каталога.
  * -Full — принудительно полная.
  * Если в журнале есть незагруженные правки — отказывается (код 2): выгрузка
    может их перезаписать. -Force — выгрузить всё равно (журнал сохраняется).
  * -All — основная конфигурация и все расширения проекта.

.EXAMPLE
  # первый раз: создаёт проект и выгружает конфигурацию
  .\Dump-Config.ps1 -Project D:\work\erp -File D:\Bases\ERP_Agent -User claude -Password "..." -Repo tcp://srv/erp -RepoUser claude -RepoPassword "..."
.EXAMPLE
  .\Dump-Config.ps1 -Extension Доработки         # из каталога проекта
.EXAMPLE
  .\Dump-Config.ps1 -Project D:\work\erp -All
#>
[CmdletBinding()]
param(
    [string]$Project,
    [string]$Extension,
    [switch]$All,
    [switch]$Full,
    [switch]$Force,
    # параметры для создания/обновления config.json
    [string]$File,
    [string]$Server,
    [string]$User,
    [string]$Password,
    [string]$Platform,
    [string]$Repo,
    [string]$RepoUser,
    [string]$RepoPassword,
    [ValidateSet('Cursor')][string]$Profile
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
. (Join-Path $PSScriptRoot '_state.ps1')

# ---------- проект и config.json ----------
$initGiven = [bool]($File -or $Server -or $User -or $Password -or $Platform -or $Repo -or $RepoUser -or $RepoPassword)
try { $projectRoot = Resolve-Project $Project }
catch {
    if (-not $initGiven) { throw }
    $projectRoot = Get-NormalizedPath (Get-Location).Path
}
$config = Get-ProjectConfig $projectRoot

if (-not $config) {
    if (-not ($File -or $Server)) {
        throw "В $projectRoot нет .claude\1c\config.json. Для первой выгрузки передай -File или -Server (и -User/-Password, -Repo...)."
    }
    $config = [pscustomobject][ordered]@{
        platform   = [string]$Platform
        infobase   = [pscustomobject][ordered]@{ file = [string]$File; server = [string]$Server; user = [string]$User; password = [string]$Password }
        repository = [pscustomobject][ordered]@{ path = [string]$Repo; user = [string]$RepoUser; password = [string]$RepoPassword }
        extensions = [pscustomobject]@{}
        srcDir     = 'src'
    }
    Save-ProjectConfig $projectRoot $config
    Write-Host "Создан проект: $projectRoot\.claude\1c\config.json"
    if ($Profile -ne 'Cursor') { Initialize-ProjectClaudeMd $projectRoot }
} elseif ($initGiven) {
    if ($File)   { $config.infobase.file = $File; $config.infobase.server = '' }
    if ($Server) { $config.infobase.server = $Server; $config.infobase.file = '' }
    if ($User)     { $config.infobase.user = $User }
    if ($Password) { $config.infobase.password = $Password }
    if ($Platform) { $config.platform = $Platform }
    if (-not $config.repository) { $config | Add-Member repository ([pscustomobject]@{ path = ''; user = ''; password = '' }) }
    if ($Repo)         { $config.repository.path = $Repo }
    if ($RepoUser)     { $config.repository.user = $RepoUser }
    if ($RepoPassword) { $config.repository.password = $RepoPassword }
    Save-ProjectConfig $projectRoot $config
    Write-Host 'config.json обновлён переданными параметрами.'
}

if ($Profile -eq 'Cursor') {
    & (Join-Path $PSScriptRoot 'Initialize-Project.ps1') -Project $projectRoot -Profile Cursor
}

# ---------- все цели ----------
if ($All) {
    $targets = @('') + @(Get-ProjectExtensions $projectRoot $config)
    foreach ($t in $targets) {
        $args2 = @{ Project = $projectRoot }
        if ($t)     { $args2.Extension = $t }
        if ($Full)  { $args2.Full = $true }
        if ($Force) { $args2.Force = $true }
        & $PSCommandPath @args2
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    exit 0
}

if ($Extension) {
    if (-not $config.extensions) { $config | Add-Member extensions ([pscustomobject]@{}) -Force }
    if (-not ($config.extensions.PSObject.Properties.Name -contains $Extension)) {
        $config.extensions | Add-Member $Extension ([pscustomobject]@{ repository = [pscustomobject]@{ path = ''; user = ''; password = '' } })
        Save-ProjectConfig $projectRoot $config
    }
}

# ---------- выгрузка одной цели ----------
$root = Get-NormalizedPath (Get-DumpDir $projectRoot $config $Extension)
New-Item -ItemType Directory -Force -Path $root | Out-Null
$isDump = Test-Path -LiteralPath (Join-Path $root 'Configuration.xml')
$targetName = if ($Extension) { "cfe/$Extension" } else { 'cf' }

if ($isDump) {
    $j = Read-Journal $root
    if ($j.Items.Count -and -not $Force) {
        Write-Host "[$targetName] В журнале есть незагруженные правки ($($j.Items.Count)) — выгрузка может их перезаписать:"
        foreach ($k in $j.Items.Keys) { Write-Host "  $($j.Items[$k])  $k" }
        Write-Host 'Сначала загрузи их (Load-Changed.ps1) или повтори с -Force.'
        exit 2
    }
}

$incremental = -not $Full -and (Test-Path -LiteralPath (Join-Path $root 'ConfigDumpInfo.xml'))
if (-not $incremental) {
    $items = @(Get-ChildItem -LiteralPath $root -Force | Where-Object { -not $_.Name.StartsWith('.') })
    if ($items.Count) {
        if (-not $isDump) { throw "$root не пуст и не похож на каталог выгрузки — очищать не буду." }
        Write-Host "[$targetName] Полная выгрузка: очищаю $root"
        $items | Remove-Item -Recurse -Force
    }
}

$cmd = @('/DumpConfigToFiles', $root, '-Format', 'Hierarchical')
if ($Extension) { $cmd += @('-Extension', $Extension) }
if ($incremental) { $cmd += @('-update', '-force') }

$kind = if ($incremental) { 'Инкрементальная' } else { 'Полная' }
Write-Host "[$targetName] $kind выгрузка"
$startUtc = (Get-Date).ToUniversalTime().AddSeconds(-1)
& (Join-Path $PSScriptRoot '1c.ps1') -Project $projectRoot -ShowCommand @cmd
$ok = ($LASTEXITCODE -eq 0)
$op = if ($incremental) { 'dump' } else { 'dump-full' }
# в историю — файлы, которые платформа записала (для инкрементальной это изменения из базы)
$written = @()
if ($ok -and $incremental) {
    $written = @(foreach ($f in ([IO.DirectoryInfo]$root).EnumerateFiles('*', 'AllDirectories')) {
        if ($f.LastWriteTimeUtc -ge $startUtc) { $rel = Get-RelPath $root $f.FullName; if ($rel -ne 'ConfigDumpInfo.xml') { $rel } }
    })
    Write-Host "[$targetName] Обновлено файлов: $($written.Count)"
}
Write-History $projectRoot $op $targetName $(if ($ok) { 'ok' } else { 'error' }) $written ''
if (-not $ok) { Write-Error "[$targetName] Выгрузка не выполнена."; exit 1 }

# время берём после выгрузки: файлы, записанные платформой, не должны считаться правками
$ib = $config.infobase
Write-SyncState $root ((Get-Date).ToUniversalTime()) (Get-InfobaseKey $ib.file $ib.server) $Extension
Write-Host "[$targetName] Готово: $root"
