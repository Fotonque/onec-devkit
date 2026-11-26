# PostToolUse-хук: если Claude изменил файл внутри выгрузки 1С проекта
# (каталог с Configuration.xml внутри проекта с .claude\1c), дописывает путь
# в журнал правок этой выгрузки: .claude\1c\state\<выгрузка>\journal.txt.
# Никогда не блокирует работу: при ошибке выходит с кодом 0
# (ошибка пишется в .claude\1c\logs\hook-errors.log, если проект найден).

$ErrorActionPreference = 'Stop'
$project = $null
try {
    . ([IO.Path]::Combine($PSScriptRoot, '..', 'skills', '1c-cli', 'scripts', '_state.ps1'))

    # stdin читаем байтами: в Windows PowerShell кодировка консоли по умолчанию не UTF-8
    $ms = New-Object IO.MemoryStream
    [Console]::OpenStandardInput().CopyTo($ms)
    $raw = [Text.Encoding]::UTF8.GetString($ms.ToArray())
    if (-not $raw.Trim()) { exit 0 }
    $evt = $raw | ConvertFrom-Json

    $path = $evt.tool_input.file_path
    if (-not $path) { exit 0 }
    if (-not [IO.Path]::IsPathRooted($path) -and $evt.cwd) { $path = Join-Path $evt.cwd $path }

    $root = Find-DumpRoot $path
    if (-not $root) { exit 0 }
    $project = Find-ProjectRoot $root
    if (-not $project) { exit 0 }

    Add-JournalEntry $root 'M' (Get-RelPath $root $path)
} catch {
    if ($project) {
        try {
            $logs = Join-Path (Get-SettingsDir $project) 'logs'
            New-Item -ItemType Directory -Force -Path $logs | Out-Null
            Add-Content -LiteralPath (Join-Path $logs 'hook-errors.log') -Value ("{0:o} {1}" -f (Get-Date), $_) -Encoding UTF8
        } catch { }
    }
}
exit 0
