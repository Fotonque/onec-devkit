[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Project,
    [ValidateSet('Cursor', 'Codex', 'Claude Code', 'Kimi')][string]$Assistant,
    [string]$McpUrl,
    [switch]$SkipMcpProbe
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '../../1c-cli/scripts/_state.ps1')
. (Join-Path $PSScriptRoot '_checks.ps1')
. (Join-Path $PSScriptRoot '_project.ps1')
. (Join-Path $PSScriptRoot '_mcp.ps1')
. (Join-Path $PSScriptRoot '_cursor.ps1')

$directory = Get-Item -LiteralPath $Project -ErrorAction SilentlyContinue
if ($directory -isnot [IO.DirectoryInfo]) { throw 'Укажи существующий корень проекта.' }
$projectRoot = $directory.FullName
$isWindowsHost = [Environment]::OSVersion.Platform -eq [PlatformID]::Win32NT

if (-not $Assistant) {
    $markers = @(
        if ($env:CURSOR_TRACE_ID -or $env:TERM_PROGRAM -eq 'cursor') { 'Cursor' }
        if ($env:CODEX_THREAD_ID) { 'Codex' }
        if ($env:CLAUDECODE -eq '1') { 'Claude Code' }
        if ($env:KIMI_CODE_SESSION_ID) { 'Kimi' }
    )
    if ($markers.Count -eq 1) { $Assistant = $markers[0] }
}
if ($Assistant) {
    New-Check 'Ассистент' 'Исправно' $Assistant
} else {
    New-Check 'Ассистент' 'Не проверено' 'Нет однозначного признака активного ассистента.' 'Уточни у пользователя и повтори с -Assistant.'
}

$checks = @('Test-Runtime', 'Test-Project')
if ($Assistant -eq 'Cursor') { $checks += 'Test-Cursor' }
foreach ($check in $checks) {
    try { & $check }
    catch { New-Check $check 'Не проверено' 'Проверка недоступна в этой среде.' 'Проверь доступ к локальным файлам и повтори диагностику.' }
}

if ($McpUrl -and -not $SkipMcpProbe) {
    $endpoint = $null
    if ([uri]::TryCreate($McpUrl, [UriKind]::Absolute, [ref]$endpoint)) {
        Test-BslMcpProtocol $endpoint
    } else {
        New-Check 'BSL MCP / протокол' 'Некорректно' 'Указан недопустимый адрес MCP.' 'Проверь локальный URI без учётных данных.'
    }
} elseif ($Assistant -ne 'Cursor') {
    New-Check 'BSL Language Server / MCP' 'Не проверено' 'Регистрация и активный транспорт зависят от сеанса ассистента.' 'Проверь список инструментов MCP и выполни диагностику тестового BSL-модуля по справке ассистента.'
}
