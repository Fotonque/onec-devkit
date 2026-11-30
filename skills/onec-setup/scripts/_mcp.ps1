function Invoke-SetupMcpRequest($Client, [uri]$Uri, [hashtable]$Message, [string]$Protocol, [string]$Session) {
    $request = [Net.Http.HttpRequestMessage]::new([Net.Http.HttpMethod]::Post, $Uri)
    try {
        $request.Headers.Accept.ParseAdd('application/json')
        $request.Headers.Accept.ParseAdd('text/event-stream')
        if ($Protocol) { $request.Headers.Add('MCP-Protocol-Version', $Protocol) }
        if ($Session) { $request.Headers.Add('Mcp-Session-Id', $Session) }
        $request.Content = [Net.Http.StringContent]::new(
            ($Message | ConvertTo-Json -Compress -Depth 8), [Text.Encoding]::UTF8, 'application/json')
        $response = $Client.SendAsync($request).GetAwaiter().GetResult()
        try {
            if (-not $response.IsSuccessStatusCode) {
                return @{ Code = [int]$response.StatusCode }
            }
            if (-not $Message.ContainsKey('id')) { return @{ Code = [int]$response.StatusCode } }
            $body = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
            $replies = if ($response.Content.Headers.ContentType.MediaType -eq 'text/event-stream') {
                foreach ($event in ($body -split '\r?\n\r?\n')) {
                    $data = @($event -split '\r?\n' | Where-Object { $_.StartsWith('data:') } |
                        ForEach-Object { $_.Substring(5).TrimStart(' ') })
                    if ($data) { ConvertFrom-Json -InputObject ($data -join "`n") }
                }
            } else { ConvertFrom-Json -InputObject $body }
            $replySession = if ($response.Headers.Contains('Mcp-Session-Id')) {
                $response.Headers.GetValues('Mcp-Session-Id') | Select-Object -First 1
            }
            return @{
                Code = [int]$response.StatusCode
                Reply = $replies | Where-Object { $_.jsonrpc -eq '2.0' -and $_.id -eq $Message.id } | Select-Object -First 1
                Session = $replySession
            }
        } finally { $response.Dispose() }
    } finally { $request.Dispose() }
}

function Test-BslMcpProtocol([uri]$Uri) {
    $label = 'BSL MCP / протокол'
    $fix = 'Проверь URI и журнал BSL LS. Для stdio, SSE или авторизованного сервера проверь инструменты из активного ассистента.'
    if (-not $Uri.IsAbsoluteUri -or -not $Uri.IsLoopback -or $Uri.Scheme -notin 'http', 'https' -or
        $Uri.UserInfo -or $Uri.Query -or $Uri.Fragment) {
        New-Check $label 'Не проверено' 'Автопроверка поддерживает локальный Streamable HTTP без данных авторизации в URL.' $fix
        return
    }
    $client = $null
    try {
        Add-Type -AssemblyName System.Net.Http
        $handler = [Net.Http.HttpClientHandler]::new()
        $handler.AllowAutoRedirect = $false
        $handler.UseProxy = $false
        $handler.UseCookies = $false
        $client = [Net.Http.HttpClient]::new($handler)
        $client.Timeout = [TimeSpan]::FromSeconds(3)
        $client.MaxResponseContentBufferSize = 1048576
        $hello = Invoke-SetupMcpRequest $client $Uri @{
            jsonrpc = '2.0'; id = 1; method = 'initialize'
            params = @{ protocolVersion = '2025-03-26'; capabilities = @{}; clientInfo = @{ name = 'onec-setup'; version = '1.0' } }
        }
        $protocol = $hello.Reply.result.protocolVersion
        if ($hello.Code -in 401,403) {
            New-Check $label 'Не проверено' 'Сервер требует авторизацию.' $fix
            return
        }
        if ($protocol -notmatch '^20\d{2}-\d{2}-\d{2}$') {
            New-Check $label 'Некорректно' 'Адрес не подтвердил MCP initialize.' $fix
            return
        }
        $initialized = Invoke-SetupMcpRequest $client $Uri @{
            jsonrpc = '2.0'; method = 'notifications/initialized'
        } $protocol $hello.Session
        $tools = Invoke-SetupMcpRequest $client $Uri @{
            jsonrpc = '2.0'; id = 2; method = 'tools/list'
        } $protocol $hello.Session
        if ($initialized.Code -lt 300 -and $tools.Reply.result.tools.name -contains 'analyze_file') {
            New-Check $label 'Исправно' 'Сервер прошёл MCP handshake и объявил analyze_file. Диагностику файла проверь из ассистента.'
        } elseif ($tools.Reply.result.nextCursor) {
            New-Check $label 'Не проверено' 'MCP ответил, но analyze_file не найден на первой странице инструментов.' $fix
        } else {
            New-Check $label 'Некорректно' 'MCP не подтвердил наличие analyze_file.' $fix
        }
    } catch {
        New-Check $label 'Не проверено' 'Локальный сервер недоступен, ответ не читается или истекло время ожидания.' $fix
    } finally {
        if ($client) { $client.Dispose() }
    }
}
