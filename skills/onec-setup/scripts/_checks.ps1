function New-Check([string]$Component, [string]$Status, [string]$Detail, [string]$Fix) {
    [pscustomobject][ordered]@{ Component = $Component; Status = $Status; Detail = $Detail; Fix = $Fix }
}

function Test-SetupFile([string]$Component, [string]$Path, [string]$Fix) {
    if (Test-Path -LiteralPath $Path -PathType Leaf) {
        New-Check $Component 'Исправно' 'Файл существует.'
    } elseif (Test-Path -LiteralPath $Path) {
        New-Check $Component 'Некорректно' 'По ожидаемому пути находится каталог.' $Fix
    } else {
        New-Check $Component 'Отсутствует' 'Файл не найден.' $Fix
    }
}

function Read-SetupJson([string]$Path, [switch]$AllowComments) {
    if (-not $Path) { return @{ Status = 'Не проверено' } }
    if (-not (Test-Path -LiteralPath $Path)) { return @{ Status = 'Отсутствует' } }
    try {
        $raw = [IO.File]::ReadAllText($Path)
        if ($AllowComments) {
            # Preserve quoted strings (including URLs) while removing JSONC comments and trailing commas.
            $raw = [regex]::Replace($raw, '("(?:\\.|[^"\\])*")|//[^\r\n]*|/\*[\s\S]*?\*/', '$1 ')
            $raw = [regex]::Replace($raw, '("(?:\\.|[^"\\])*")|,(?=\s*[}\]])', '$1')
        }
        if ($raw -notmatch '^\s*\{') { return @{ Status = 'Некорректно' } }
        return @{ Status = 'Исправно'; Data = ConvertFrom-Json -InputObject $raw }
    } catch [UnauthorizedAccessException] {
        return @{ Status = 'Не проверено' }
    } catch [IO.IOException] {
        return @{ Status = 'Не проверено' }
    } catch {
        return @{ Status = 'Некорректно' }
    }
}

function Test-Runtime {
    New-Check 'PowerShell' 'Исправно' ("Текущий процесс: " + $PSVersionTable.PSVersion)
    if (-not $isWindowsHost) {
        New-Check 'Конфигуратор 1С' 'Не проверено' 'Пакетный CLI DevKit рассчитан на Windows.' 'Для операций Конфигуратора используй Windows.'
    } else {
        $settings = Read-SetupJson (Join-Path (Get-SettingsDir $projectRoot) 'config.json')
        $configured = $settings.Data.platform
        $roots = @($env:ProgramFiles, ${env:ProgramFiles(x86)}) | Where-Object { $_ } | Select-Object -Unique
        $platform = if ($configured) {
            Test-Path -LiteralPath $configured -PathType Leaf
        } else {
            foreach ($root in $roots) {
                Get-ChildItem -LiteralPath (Join-Path $root '1cv8') -Directory -ErrorAction SilentlyContinue |
                    Where-Object { $_.Name -match '^8\.3\.\d+\.\d+$' -and (Test-Path -LiteralPath (Join-Path $_.FullName 'bin/1cv8.exe') -PathType Leaf) } |
                    Select-Object -First 1
            }
        }
        if ($platform) {
            New-Check 'Конфигуратор 1С' 'Исправно' 'Исполняемый файл найден. Запуск не выполнялся.'
        } elseif ($configured) {
            New-Check 'Конфигуратор 1С' 'Некорректно' 'Заданный в DevKit файл недоступен.' 'Укажи действительный путь к 1cv8.exe в config.json.'
        } else {
            New-Check 'Конфигуратор 1С' 'Отсутствует' '1cv8.exe не найден в стандартных каталогах.' 'Установи 1С 8.3 или задай platform для нестандартной установки.'
        }
    }

    $interpreters = @(Get-Command -Name python3,python,py -CommandType Application -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -notmatch '[\\/]WindowsApps[\\/]' } | Select-Object -ExpandProperty Source -Unique)
    $pythonVersion = foreach ($interpreter in $interpreters) {
        try { $check = & $interpreter --version 2>&1 | Out-String }
        catch { continue }
        if ($LASTEXITCODE -eq 0 -and $check -match 'Python (3\.\d+\.\d+)') { $Matches[1]; break }
    }
    if ($pythonVersion) {
        New-Check 'Python 3' 'Исправно' $pythonVersion
    } elseif ($interpreters) {
        New-Check 'Python 3' 'Некорректно' 'Найденная команда не подтвердила Python 3.' 'Проверь интерпретатор для сборки форм и расширений.'
    } else {
        New-Check 'Python 3' 'Отсутствует' 'Рабочая команда Python не найдена в PATH.' 'Установи Python 3 для сборки форм и расширений.'
    }
    if (Get-Command java -CommandType Application -ErrorAction SilentlyContinue) {
        New-Check 'Java (для самостоятельного BSL LS)' 'Исправно' 'Команда найдена в PATH. Совместимость с версией сервера не проверялась.'
    } else {
        New-Check 'Java (для самостоятельного BSL LS)' 'Не проверено' 'Java не найдена в PATH. Расширение может использовать собственную среду.' 'Проверь требования выбранной сборки сервера, если запускаешь её отдельно.'
    }
    if ($Assistant -ne 'Cursor' -and (Get-Command bsl-language-server -CommandType Application -ErrorAction SilentlyContinue)) {
        New-Check 'BSL Language Server (CLI)' 'Исправно' 'Команда найдена в PATH. Активность сервера не проверялась.'
    }
}
