# onec-devkit

Плагин для AI-агентов (Claude Code, Codex, Cursor, Kimi) с инструментами разработки 1С:Предприятие 8.3.

## Скиллы

| Скилл | Назначение |
|---|---|
| `onec-bsl` | Стандарты кода BSL и запросов 1С (v8std + правила sonar-bsl): написание кода, аудит производительности и корректности, блокировки, клиент-сервер, оформление модулей |
| `1c-cli` | Пакетный режим Конфигуратора из командной строки: выгрузка/загрузка конфигурации и расширений в XML (в т.ч. только изменённых объектов), cf/cfe/dt, хранилище конфигурации |
| `onec-extension-structure` | Генерация структуры расширения 1С из компактного DSL (`extension.structure.1cdsl`): объекты, реквизиты, регистры, подсистемы, БСП, HTTP-сервисы; сборка XML-метаданных и BSL-модулей |
| `form-compile` | Создание управляемых форм 1С из `.1cform` DSL и компиляция в `Ext/Form.xml` |
| `onec-setup` | Диагностика среды, проекта, BSL Language Server и MCP. Подготовка файлов нового проекта по согласованию |
| `1c-data-http` | Чтение и запись данных ИБ по HTTP без COM: расширение «АгентДанных» (`/hs/agent`) и OData; публикация файловой ИБ автономным сервером `ibsrv`, серверной — веб-сервером |

Для первой настройки или диагностики ошибки попросите ассистента запустить
`onec-setup`. Из PowerShell можно выполнить проверку напрямую:

```powershell
& "<путь к пакету>/skills/onec-setup/scripts/Test-Environment.ps1" -Project "<корень проекта>" -Assistant Cursor | Format-List
```

Для другого ассистента укажите `Codex`, `'Claude Code'` или `Kimi`.
Скрипт возвращает статусы и способы устранения, не подключаясь к ИБ или
хранилищу. `-SkipMcpProbe` отключает сетевую проверку локального MCP.

## Хук

`hooks/` записывает правки агента внутри выгрузки проекта в журнал. В Claude Code
используется `PostToolUse`, в Cursor — `afterFileEdit`. По журналу `Load-Changed.ps1`
(скилл `1c-cli`) загружает в базу только изменённые объекты.

## Требования

- Windows, Windows PowerShell 5.1+ (для `1c-cli` и хука)
- Платформа 1С 8.3 (для `1c-cli` и сборки расширений)
- Python 3 (для скриптов `onec-extension-structure`, `form-compile` и `1c-data-http`)
- Платформа 1С 8.3.24+ с утилитами `ibsrv` и `ibcmd` (для публикации и установки расширения в `1c-data-http`)

## Установка

### Claude Code

Каталог плагина одновременно является маркетплейсом (`.claude-plugin/marketplace.json`):

```
/plugin marketplace add https://github.com/RazhevII/onec-devkit
/plugin install onec-devkit@aib-1c
```

Для отладки без установки: `claude --plugin-dir <путь>`.

### codex

Репозиторий содержит `.codex-plugin/plugin.json` — подключайте как плагин codex
из локального клона или по URL репозитория.

### Cursor

Для локальной установки скопируйте каталог плагина в
`%USERPROFILE%\.cursor\plugins\local\onec-devkit`. В копии должны быть
`.cursor-plugin/plugin.json`, `skills/` и `hooks/`. Перезагрузите окно через
**Developer: Reload Window**, затем проверьте плагин и хук в **Customize**.
Локальный импорт должен быть разрешён настройками Cursor.

В чате Agent выберите скилл через меню `/`: `1c-cli`, `onec-bsl`,
`onec-extension-structure`, `form-compile` или `onec-setup`. Используйте имя из меню.
BSL MCP подключается отдельно, если проекту нужны диагностика и навигация.

Откройте корень проекта 1С. Для готовой выгрузки настройте `.cursorignore` без
подключения к ИБ. Выполните из корня проекта в PowerShell:

```powershell
$scripts = Join-Path $env:USERPROFILE '.cursor/plugins/local/onec-devkit/skills/1c-cli/scripts'
& (Join-Path $scripts 'Initialize-Project.ps1') -Project (Get-Location).Path -Profile Cursor
& (Join-Path $scripts 'Get-Changes.ps1')
& (Join-Path $scripts 'Load-Changed.ps1') -DryRun -SkipConflictCheck
```

Для новой выгрузки передайте `-Profile Cursor` в `Dump-Config.ps1`.
Настройки и журнал хранятся в `.claude/1c` и доступны обоим редакторам.
В корневом `AGENTS.md` можно описать название и версию конфигурации, режим
совместимости, версию БСП, расположение выгрузки и ограничения проекта.
Вносите только проверенные сведения.

Проверьте хук правкой BSL-файла через Agent и повторным запуском
`Get-Changes.ps1`. Если правка сделана вручную, через Tab, терминал или
генератор, используйте `Mark-Changed.ps1 <путь>`, для удаления добавьте
`-Deleted`. Для расширения передайте `-Extension <имя>` в команды просмотра и
планирования. Перед фактической загрузкой проверьте цель и план на тестовой ИБ.

[Документация Cursor по установке плагинов](https://cursor.com/docs/plugins) ·
[Документация Cursor по хукам](https://cursor.com/docs/hooks)

### Kimi

Репозиторий содержит `kimi.plugin.json` — регистрируется в personal market
(`kimi-daimon kimi-plugin register-personal <путь>`), затем установка с вкладки **Personal**.

## Структура

```
onec-devkit/
  .claude-plugin/         манифест Claude Code + маркетплейс
  .codex-plugin/          манифест codex
  .cursor-plugin/         манифест Cursor
  kimi.plugin.json        манифест Kimi
  skills/
    onec-bsl/             стандарты кода (только SKILL.md)
    1c-cli/               SKILL.md + scripts/ (PowerShell) + reference/
    onec-extension-structure/  SKILL.md + scripts/ (Python, PowerShell) + references/
    form-compile/         SKILL.md + scripts/ (Python)
    onec-setup/           диагностика среды, справки ассистентов и шаблоны проекта
    1c-data-http/         SKILL.md + scripts/ (Python) + extension/ + examples/ + references/
  hooks/                  хуки журнала правок для Claude Code и Cursor
```

## Авторы скиллов

- `onec-bsl`, `onec-extension-structure`, `form-compile` — Ivan Razhevy
- `1c-cli` и хук — Victor
- `1c-data-http` — igor
