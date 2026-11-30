# Cursor

1. В **Extensions** проверь расширение **Language 1C (BSL)**
   (`1c-syntax.language-1c-bsl`) и его активацию в текущем профиле. Открой
   BSL-модуль, проверь **Problems** и журнал расширения в **Output**.
2. Сверь настройки User, Workspace и Folder в активном окне. Скрипт читает
   стандартный User settings и `.vscode/settings.json` в корне. Профили,
   удалённые окна, multi-root workspace и настройки языка проверяй в UI.
3. Если уже есть рабочий BSL MCP, используй его. Для запуска вместе с LSP проверь
   `language-1c-bsl.languageServerEnabled`,
   `language-1c-bsl.languageServerMcpEnabled` и
   `language-1c-bsl.languageServerMcpPort`. Выбери свободный порт для workspace.
   При двух окнах проверь журнал на ошибку bind и принадлежность диагностики
   нужному проекту. Для локального сервера проверь loopback-привязку.
4. Сверь **Settings → Tools & MCP** и записи в `~/.cursor/mcp.json` и
   `.cursor/mcp.json`. При использовании Streamable HTTP существующего локального
   сервера адрес имеет вид `http://localhost:<порт>/mcp`. Проверь доступность
   `analyze_file` и выполни анализ одного тестового файла.
5. В **Customize** проверь User Rules и активный DevKit. В **Hooks** проверь
   `afterFileEdit`, затем внеси небольшую правку агентом в тестовой выгрузке
   и проверь `Get-Changes.ps1`. Сохрани действующие правила разработки 1С.
6. Проверь Privacy Mode, исключения и подтверждения терминала и MCP в текущем
   профиле. `.cursorignore` ограничивает контекст редактора. Терминал и MCP
   требуют собственной настройки доступа.

[Расширение и ключи настроек](https://github.com/1c-syntax/vsc-language-1c-bsl/blob/master/package.json)
· [Режим BSL MCP](https://1c-syntax.github.io/bsl-language-server/en/features/McpMode/)
· [Исключения Cursor](https://cursor.com/docs/reference/ignore-file)
