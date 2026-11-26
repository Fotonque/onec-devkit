<#
.SYNOPSIS
  Обёртка над пакетным режимом Конфигуратора 1С.

.DESCRIPTION
  Добавляет обязательные ключи (/DisableStartupDialogs, /Out, /DumpResult),
  подставляет подключение и учётные данные, запускает 1cv8.exe, печатает лог
  платформы и возвращает код 0/1.

  Подключение берётся из .claude\1c\config.json проекта (-Project или
  ближайший проект от текущего каталога). Явные параметры -File/-Server/-User/
  -Password/-Platform/-Repo... имеют приоритет над config.json.
  -WithRepo — подставить хранилище из config.json (основное или, с -RepoExtension,
  хранилище расширения).

  Логи платформы — в .claude\1c\logs\ (вне проекта — во временной папке).

.EXAMPLE
  .\1c.ps1 /DumpCfg D:\out\dev.cf                                # из каталога проекта
.EXAMPLE
  .\1c.ps1 -Project D:\work\erp -WithRepo /ConfigurationRepositoryUpdateCfg -force
.EXAMPLE
  .\1c.ps1 -WithRepo -RepoExtension Доработки /ConfigurationRepositoryUpdateCfg -Extension Доработки -force
#>
[CmdletBinding(PositionalBinding = $false)]
param(
    [string]$Project,
    [string]$File,
    [string]$Server,
    [string]$User,
    [string]$Password,
    [switch]$WithRepo,
    [string]$RepoExtension,
    [string]$Repo,
    [string]$RepoUser,
    [string]$RepoPassword,
    [string]$Platform,
    [string]$Mode = 'DESIGNER',
    [string]$LogDir,
    [switch]$ShowCommand,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Command
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
. (Join-Path $PSScriptRoot '_state.ps1')

function Find-Platform {
    $roots = @("$env:ProgramFiles\1cv8", "${env:ProgramFiles(x86)}\1cv8") | Where-Object { $_ -and (Test-Path $_) }
    $found = foreach ($r in $roots) {
        Get-ChildItem $r -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match '^\d+\.\d+\.\d+\.\d+$' -and (Test-Path (Join-Path $_.FullName 'bin\1cv8.exe')) } |
            ForEach-Object { [pscustomobject]@{ Ver = [version]$_.Name; Exe = (Join-Path $_.FullName 'bin\1cv8.exe') } }
    }
    if (-not $found) { throw "1cv8.exe не найден. Укажи platform в config.json или -Platform." }
    ($found | Sort-Object Ver | Select-Object -Last 1).Exe
}

function Quote([string]$s) {
    if ($s -match '^[/-][^\s"]*$') { return $s }      # ключ без пробелов
    return '"' + ($s -replace '"', '""') + '"'
}

if (-not $Command) { throw "Не переданы команды Конфигуратора." }

# ---------- подключение из проекта ----------
$projectRoot = $null
$config = $null
if ($Project -or -not ($File -or $Server)) {
    $projectRoot = Resolve-Project $Project
    $config = Get-ProjectConfig $projectRoot
    if (-not $config) { throw "Нет $projectRoot\.claude\1c\config.json. Создай его (см. скилл, раздел «Проект»)." }
}
if ($config) {
    $ib = $config.infobase
    if (-not $File -and -not $Server -and $ib) {
        if ($ib.file) { $File = $ib.file } elseif ($ib.server) { $Server = $ib.server }
    }
    if (-not $User -and $ib -and $ib.user) { $User = $ib.user; if (-not $Password) { $Password = $ib.password } }
    if (-not $Platform -and $config.platform) { $Platform = $config.platform }
    if ($WithRepo -and -not $Repo) {
        $r = $null
        if ($RepoExtension -and $config.extensions -and $config.extensions.$RepoExtension) { $r = $config.extensions.$RepoExtension.repository }
        if (-not $r -and -not $RepoExtension) { $r = $config.repository }
        if (-not $r -or -not $r.path) {
            throw ("В config.json не задано хранилище" + $(if ($RepoExtension) { " для расширения «$RepoExtension» (extensions.$RepoExtension.repository)" } else { ' (repository)' }) + '.')
        }
        $Repo = $r.path
        if (-not $RepoUser) { $RepoUser = $r.user; if (-not $RepoPassword) { $RepoPassword = $r.password } }
    }
}
if ($WithRepo -and -not $Repo) { throw 'Для -WithRepo нужен проект с хранилищем в config.json или -Repo.' }
if (-not $File -and -not $Server -and $Mode -ne 'CREATEINFOBASE') { throw "Не задана база: infobase.file/server в config.json или -File/-Server." }
if (-not $Platform) { $Platform = Find-Platform }

if (-not $LogDir) {
    $LogDir = if ($projectRoot) { Join-Path (Get-SettingsDir $projectRoot) 'logs' } else { Join-Path ([IO.Path]::GetTempPath()) '1c-cli' }
}
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
# логи платформы старше 14 дней не храним (история операций — в history.log)
Get-ChildItem -LiteralPath $LogDir -File -Filter '*-*.*' -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match '^(out|result)-' -and $_.LastWriteTime -lt (Get-Date).AddDays(-14) } |
    Remove-Item -Force -ErrorAction SilentlyContinue
$stamp  = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$outLog = Join-Path $LogDir "out-$stamp.log"
$result = Join-Path $LogDir "result-$stamp.txt"

$parts = New-Object System.Collections.Generic.List[string]
$parts.Add($Mode)
if ($File)   { $parts.Add('/F'); $parts.Add((Quote $File)) }
if ($Server) { $parts.Add('/S'); $parts.Add((Quote $Server)) }
if ($User)   { $parts.Add('/N'); $parts.Add((Quote $User)) }
if ($Password) { $parts.Add('/P'); $parts.Add((Quote $Password)) }
if ($Repo) {
    $parts.Add('/ConfigurationRepositoryF'); $parts.Add((Quote $Repo))
    if ($RepoUser)     { $parts.Add('/ConfigurationRepositoryN'); $parts.Add((Quote $RepoUser)) }
    if ($RepoPassword) { $parts.Add('/ConfigurationRepositoryP'); $parts.Add((Quote $RepoPassword)) }
}
$parts.Add('/DisableStartupDialogs'); $parts.Add('/DisableStartupMessages')
$parts.Add('/Out'); $parts.Add((Quote $outLog))
$parts.Add('/DumpResult'); $parts.Add((Quote $result))
foreach ($c in $Command) { $parts.Add((Quote $c)) }

$argLine = $parts -join ' '
if ($ShowCommand) {
    $masked = $argLine
    foreach ($secret in @($Password, $RepoPassword)) {
        if ($secret) { $masked = $masked.Replace((Quote $secret), '"***"') }
    }
    Write-Host "> `"$Platform`" $masked"
}

$sw = [Diagnostics.Stopwatch]::StartNew()
$proc = Start-Process -FilePath $Platform -ArgumentList $argLine -Wait -PassThru -NoNewWindow
$sw.Stop()

function Read-Text([string]$path) {
    if (-not (Test-Path $path)) { return '' }
    $bytes = [IO.File]::ReadAllBytes($path)
    $utf8 = New-Object System.Text.UTF8Encoding($false, $true)
    try { return $utf8.GetString($bytes).TrimStart([char]0xFEFF) }
    catch { return [Text.Encoding]::GetEncoding(1251).GetString($bytes) }
}

$code = (Read-Text $result).Trim()
$log  = Read-Text $outLog

if ($log.Trim()) { Write-Host "---- лог 1С ($outLog) ----"; Write-Host $log.Trim() }
Write-Host ("---- 1cv8 exit={0} result={1} time={2:n0}s ----" -f $proc.ExitCode, ($(if ($code) { $code } else { 'нет' })), $sw.Elapsed.TotalSeconds)

if ($code -eq '0') { exit 0 }
if (-not $code -and $proc.ExitCode -eq 0 -and $Mode -eq 'CREATEINFOBASE') { exit 0 }
exit 1
