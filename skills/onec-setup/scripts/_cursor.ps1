function Test-Cursor {
    $profileHome = [Environment]::GetFolderPath('UserProfile')
    if (-not $profileHome) {
        $profileHome = if ($isWindowsHost) { $env:USERPROFILE } else { $env:HOME }
    }
    $cursorHome = if ($profileHome) { Join-Path $profileHome '.cursor' }
    $userData = if ($isWindowsHost -and $env:APPDATA) { Join-Path $env:APPDATA 'Cursor/User' }
        elseif ([Environment]::OSVersion.Platform -eq [PlatformID]::Unix -and (Test-Path '/Applications')) {
            if ($profileHome) { Join-Path $profileHome 'Library/Application Support/Cursor/User' }
        } else {
            $configHome = if ($env:XDG_CONFIG_HOME) { $env:XDG_CONFIG_HOME }
                elseif ($profileHome) { Join-Path $profileHome '.config' }
            if ($configHome) { Join-Path $configHome 'Cursor/User' }
        }
    $extensionRoot = if ($cursorHome) { Join-Path $cursorHome 'extensions' }
    $extension = if ($extensionRoot) {
        Get-ChildItem -LiteralPath $extensionRoot -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match '^(1c-syntax|evilbeaver)\.language-1c-bsl-' -and (Test-Path -LiteralPath (Join-Path $_.FullName 'package.json') -PathType Leaf) }
    }
    if ($extension) {
        New-Check 'Cursor / Language 1C (BSL)' 'Исправно' 'Пакет найден в стандартном каталоге. Активацию проверь в окне проекта.'
    } elseif ($extensionRoot -and (Test-Path -LiteralPath $cursorHome -PathType Container)) {
        New-Check 'Cursor / Language 1C (BSL)' 'Отсутствует' 'Пакет не найден в стандартном каталоге расширений.' 'Проверь Extensions в активном профиле; установи расширение, если его там нет.'
    } else {
        New-Check 'Cursor / Language 1C (BSL)' 'Не проверено' 'Каталог расширений по умолчанию недоступен.' 'Проверь Extensions в активном профиле.'
    }

    $effective = @{}
    foreach ($scope in @(
        @{ Name = 'глобальные'; Path = if ($userData) { Join-Path $userData 'settings.json' } },
        @{ Name = 'проектные'; Path = Join-Path $projectRoot '.vscode/settings.json' }
    )) {
        $settings = Read-SetupJson $scope.Path -AllowComments
        $status = if ($settings.Status -eq 'Отсутствует') { 'Не проверено' } else { $settings.Status }
        if ($status -eq 'Исправно') {
            New-Check "Cursor / настройки BSL ($($scope.Name))" $status 'Файл настроек читается.'
        } else {
            New-Check "Cursor / настройки BSL ($($scope.Name))" $status 'Настройки из этого источника недоступны.' 'Сверь User и Workspace Settings активного окна Cursor.'
        }
        foreach ($name in 'languageServerEnabled', 'languageServerMcpEnabled', 'languageServerMcpPort') {
            $property = $settings.Data.PSObject.Properties | Where-Object Name -eq "language-1c-bsl.$name" | Select-Object -First 1
            if ($property) { $effective[$name] = $property.Value }
        }
    }
    if ($effective.ContainsKey('languageServerEnabled') -and $effective.languageServerEnabled -isnot [bool]) {
        New-Check 'Cursor / BSL Language Server' 'Некорректно' 'Параметр запуска LSP должен быть логическим.' 'Проверь Language Server Enabled.'
    } elseif ($effective.languageServerEnabled -eq $false) {
        New-Check 'Cursor / BSL Language Server' 'Некорректно' 'LSP отключён в проверенных настройках.' 'Проверь действующий профиль и включи сервер, если он нужен в этом окне.'
    } else {
        New-Check 'Cursor / BSL Language Server' 'Не проверено' 'Активацию LSP и связь с редактором из оболочки подтвердить нельзя.' 'Открой BSL-файл и проверь диагностику в Problems и журнал расширения.'
    }
    $port = 0
    if ($effective.ContainsKey('languageServerMcpEnabled') -and $effective.languageServerMcpEnabled -isnot [bool]) {
        New-Check 'Cursor / включение MCP' 'Некорректно' 'Параметр включения MCP должен быть логическим.' 'Сверь languageServerMcpEnabled в активном профиле.'
    } elseif ($effective.languageServerMcpEnabled -eq $true) {
        if ([int]::TryParse([string]$effective.languageServerMcpPort, [ref]$port) -and $port -ge 1 -and $port -le 65535) {
            New-Check 'Cursor / включение MCP' 'Исправно' 'В проверенных настройках расширения MCP включён и порт задан.'
        } else {
            $port = 0
            New-Check 'Cursor / включение MCP' 'Некорректно' 'MCP включён без допустимого порта.' 'Задай уникальный порт для этого рабочего пространства.'
        }
    } else {
        New-Check 'Cursor / включение MCP' 'Не проверено' 'Расширение не включает MCP в прочитанных настройках. Отдельный сервер или другой профиль могут его предоставлять.' 'Сверь действующую настройку в Cursor и уже зарегистрированные серверы.'
    }
    Test-CursorMcp $cursorHome $port
    $rules = if ($cursorHome) {
        Get-ChildItem -LiteralPath (Join-Path $cursorHome 'rules') -File -ErrorAction SilentlyContinue |
            Where-Object { $_.Extension -in '.md', '.mdc' } | Where-Object {
                Select-String -LiteralPath $_.FullName -Pattern '\bBSL\b|1С:Предприятие|1C:Enterprise' -Quiet -ErrorAction SilentlyContinue
            }
    }
    if ($rules) {
        New-Check 'Cursor / глобальные правила 1С' 'Исправно' 'Найдены файлы, относящиеся к BSL. Применимость правила проверь в Customize.'
    } else {
        New-Check 'Cursor / глобальные правила 1С' 'Не проверено' 'Пользовательские правила могут храниться в профиле Cursor.' 'Проверь Customize → Rules. Используй имеющиеся правила и скилл onec-bsl.'
    }
    $hook = Read-SetupJson (Join-Path $PSScriptRoot '../../../hooks/cursor-hooks.json')
    if ($hook.Data.hooks.afterFileEdit) {
        New-Check 'Cursor / хук DevKit' 'Не проверено' 'Конфигурация afterFileEdit в пакете найдена; активность зависит от установленной копии и политик.' 'Проверь Customize → Hooks и запись тестовой правки агента.'
    } else {
        New-Check 'Cursor / хук DevKit' $(
            if ($hook.Status -eq 'Исправно') { 'Некорректно' } else { $hook.Status }
        ) 'Конфигурация afterFileEdit недоступна в текущем пакете.' 'Проверь комплектность установленного DevKit.'
    }
    New-Check 'Cursor / конфиденциальность и разрешения' 'Не проверено' 'Действующий режим зависит от профиля, политик и сеанса.' 'Сверь Privacy Mode, исключения и подтверждения терминала и MCP в текущем окне.'
}

function Test-CursorMcp([string]$CursorHome, [int]$Port) {
    $registrations = @(
        $paths = @(
            if ($CursorHome) { Join-Path $CursorHome 'mcp.json' }
            Join-Path $projectRoot '.cursor/mcp.json'
        )
        foreach ($path in $paths) {
            $document = Read-SetupJson $path -AllowComments
            if ($document.Status -in 'Некорректно', 'Не проверено') {
                New-Check 'Cursor / файл регистрации MCP' $document.Status 'Один из файлов MCP недоступен или не читается как JSON.' 'Проверь глобальный и проектный mcp.json локально.'
            }
            foreach ($entry in $document.Data.mcpServers.PSObject.Properties) {
                $uri = $null
                $localUrl = [uri]::TryCreate([string]$entry.Value.url, [UriKind]::Absolute, [ref]$uri) -and
                    $uri.Scheme -in 'http', 'https' -and $uri.IsLoopback
                $named = $entry.Name -match '(?i)(^|[-_. ])bsl($|[-_. ])' -or
                    ($entry.Value.args -join ' ') -match '(?i)bsl-language-server'
                if ($named -or ($Port -and $localUrl -and $uri.Port -eq $Port -and $uri.AbsolutePath -eq '/mcp')) {
                    [pscustomobject]@{ Uri = $uri; Local = $localUrl; Disabled = $entry.Value.disabled -eq $true }
                }
            }
        }
    )
    $registrations | Where-Object { $_.PSObject.Properties['Component'] }
    $servers = @($registrations | Where-Object { $_.PSObject.Properties['Uri'] -and -not $_.Disabled })
    if ($servers.Count -gt 1) {
        New-Check 'Cursor / регистрация BSL MCP' 'Не проверено' 'Найдено несколько активных записей BSL MCP в разных областях или под разными именами.' 'Проверь, какую запись использует активное окно, и устрани лишнее только после согласования.'
    } elseif ($servers.Count -eq 1) {
        New-Check 'Cursor / регистрация BSL MCP' 'Исправно' 'Найдена одна запись в проверенных файлах. Использование в сеансе не подтверждено.'
    } else {
        New-Check 'Cursor / регистрация BSL MCP' 'Не проверено' 'Запись BSL MCP в прочитанных файлах не найдена; перечень активных MCP недоступен.' 'Проверь список MCP в Cursor, прежде чем добавлять сервер.'
    }

    $server = if ($servers.Count -eq 1) { $servers[0] }
    if ($server.Local -and $Port -and $server.Uri.Port -ne $Port) {
        New-Check 'Cursor / согласованность порта' 'Не проверено' 'Порты расширения и регистрации различаются; возможно, используется отдельный сервер.' 'Сверь назначение регистрации перед исправлением порта.'
    }
    $probeUri = if ($server.Local) { $server.Uri }
        elseif ($Port -and $servers.Count -eq 0) { [uri]"http://localhost:$Port/mcp" }
    $ports = @($Port; if ($probeUri) { $probeUri.Port }) | Where-Object { $_ } | Select-Object -Unique
    foreach ($endpointPort in $ports) {
        Test-CursorListener $endpointPort
    }
    if ($McpUrl -and -not $SkipMcpProbe) { return }
    if (-not $probeUri -or $SkipMcpProbe) {
        New-Check 'Cursor / протокол BSL MCP' 'Не проверено' 'Проверка локального HTTP MCP пропущена или транспорт требует проверки из ассистента.' 'Проверь регистрацию и вызови диагностику тестового BSL-модуля через MCP.'
        return
    }
    Test-BslMcpProtocol $probeUri
}

function Test-CursorListener([int]$Port) {
    try {
        $listeners = @([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() |
            Where-Object Port -eq $Port)
    } catch {
        New-Check "Cursor / порт $Port" 'Не проверено' 'Список сокетов недоступен.' 'Проверь TCP listeners в ОС.'
        return
    }
    if (-not $listeners) {
        New-Check "Cursor / порт $Port" 'Отсутствует' 'Локальный TCP listener не найден.' 'Открой BSL-файл и проверь журнал запуска BSL LS и настройки порта.'
        return
    }
    $addresses = ($listeners.Address.IPAddressToString | Sort-Object -Unique) -join ', '
    if ($listeners | Where-Object { -not [Net.IPAddress]::IsLoopback($_.Address) }) {
        New-Check "Cursor / порт $Port" 'Некорректно' "TCP listener доступен за пределами loopback: $addresses." 'Уточни владельца сокета и для локального MCP настрой прослушивание только loopback.'
    } else {
        New-Check "Cursor / порт $Port" 'Исправно' "TCP listener найден на loopback: $addresses."
    }
    if ($isWindowsHost -and (Get-Command Get-NetTCPConnection -ErrorAction SilentlyContinue)) {
        $owners = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty OwningProcess -Unique)
        if ($owners.Count -gt 1) {
            New-Check "Cursor / конфликт порта $Port" 'Некорректно' 'TCP listener на этом порту принадлежит нескольким процессам.' 'Сверь владельцев сокетов и используй разные порты для независимых окон.'
            return
        }
    }
    New-Check "Cursor / конфликт порта $Port" 'Не проверено' 'Сокет не показывает, сколько экземпляров пытались запуститься и какой проект обслуживается.' 'Проверь журнал BSL LS на ошибку bind и повтори проверку при двух открытых окнах.'
}
