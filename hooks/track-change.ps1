# PostToolUse-хук: если Claude изменил файл внутри выгрузки 1С проекта
# (каталог с Configuration.xml внутри проекта с .claude\1c), дописывает путь
# в журнал правок этой выгрузки: .claude\1c\state\<выгрузка>\journal.txt.
# Никогда не блокирует работу: при ошибке выходит с кодом 0
# (ошибка пишется в .claude\1c\logs\hook-errors.log, если проект найден).

param([switch]$Cursor)

$ErrorActionPreference = 'Stop'
$project = $null
try {
    . ([IO.Path]::Combine($PSScriptRoot, '..', 'skills', '1c-cli', 'scripts', '_state.ps1'))

    # Cursor passes JSON in the pipeline. Claude sends UTF-8 bytes on stdin.
    if ($Cursor) {
        $raw = $input -join "`n"
    } else {
        $ms = New-Object IO.MemoryStream
        [Console]::OpenStandardInput().CopyTo($ms)
        $raw = [Text.Encoding]::UTF8.GetString($ms.ToArray())
    }
    if (-not $raw.Trim()) { exit 0 }
    $evt = $raw | ConvertFrom-Json

    $path = if ($Cursor) { $evt.file_path } else { $evt.tool_input.file_path }
    if (-not $path) { exit 0 }
    if ($Cursor -and $path -notmatch '^(?:[a-zA-Z]:[\\/]|\\\\)') { exit 0 }
    if (-not [IO.Path]::IsPathRooted($path) -and $evt.cwd) { $path = Join-Path $evt.cwd $path }

    $root = Find-DumpRoot $path
    if (-not $root) { exit 0 }
    $project = Find-ProjectRoot $root
    if (-not $project) { exit 0 }

    if ($Cursor) {
        $cursorProject = $project
        $project = $null
        $insideWorkspace = $false
        foreach ($workspace in $evt.workspace_roots) {
            $workspacePath = Get-NormalizedPath $workspace
            if ($cursorProject -eq $workspacePath -or
                $cursorProject.StartsWith($workspacePath + '\', [StringComparison]::OrdinalIgnoreCase)) {
                $insideWorkspace = $true
                break
            }
        }
        if (-not $insideWorkspace) { exit 0 }

        # Reject reparse points before reading project settings or writing state.
        $settings = Get-SettingsDir $cursorProject
        $dumpName = (Get-RelPath $cursorProject $root) -replace '/', '_'
        $journal = Join-Path $settings "state/$dumpName/journal.txt"
        foreach ($candidate in (Get-NormalizedPath $path), (Join-Path $settings 'config.json'), $journal) {
            for ($itemPath = $candidate; $itemPath; $itemPath = Split-Path -Parent $itemPath) {
                if ((Test-Path -LiteralPath $itemPath) -and
                    ((Get-Item -Force -LiteralPath $itemPath).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                    exit 0
                }
            }
        }

        $config = Get-ProjectConfig $cursorProject
        if (-not $config) { exit 0 }
        $mainDump = Get-NormalizedPath (Get-DumpDir $cursorProject $config '')
        $extensionParent = Get-NormalizedPath (Join-Path (Get-SrcDir $cursorProject $config) 'cfe')
        if ($root -ne $mainDump -and (Split-Path -Parent $root) -ne $extensionParent) { exit 0 }
    }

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
