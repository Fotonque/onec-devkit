# onec-devkit

Плагин для AI-агентов (Claude Code, codex, Kimi) с инструментами разработки 1С:Предприятие 8.3.

## Скиллы

| Скилл | Назначение |
|---|---|
| `onec-bsl` | Стандарты кода BSL и запросов 1С (v8std + правила sonar-bsl): написание кода, аудит производительности и корректности, блокировки, клиент-сервер, оформление модулей |
| `1c-cli` | Пакетный режим Конфигуратора из командной строки: выгрузка/загрузка конфигурации и расширений в XML (в т.ч. только изменённых объектов), cf/cfe/dt, хранилище конфигурации |
| `onec-extension-structure` | Генерация структуры расширения 1С из компактного DSL (`extension.structure.1cdsl`): объекты, реквизиты, регистры, подсистемы, БСП, HTTP-сервисы; сборка XML-метаданных и BSL-модулей |
| `form-compile` | Создание управляемых форм 1С из `.1cform` DSL и компиляция в `Ext/Form.xml` |

## Хук

`hooks/` — PostToolUse-хук для Claude Code: при каждом `Edit`/`Write` файла внутри
выгрузки проекта записывает путь в журнал правок. По журналу `Load-Changed.ps1`
(скилл `1c-cli`) загружает в базу только изменённые объекты.

## Требования

- Windows, Windows PowerShell 5.1+ (для `1c-cli` и хука)
- Платформа 1С 8.3 (для `1c-cli` и сборки расширений)
- Python 3 (для скриптов `onec-extension-structure` и `form-compile`)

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

### Kimi

Репозиторий содержит `kimi.plugin.json` — регистрируется в personal market
(`kimi-daimon kimi-plugin register-personal <путь>`), затем установка с вкладки **Personal**.

## Структура

```
onec-devkit/
  .claude-plugin/         манифест Claude Code + маркетплейс
  .codex-plugin/          манифест codex
  kimi.plugin.json        манифест Kimi
  skills/
    onec-bsl/             стандарты кода (только SKILL.md)
    1c-cli/               SKILL.md + scripts/ (PowerShell) + reference/
    onec-extension-structure/  SKILL.md + scripts/ (Python, PowerShell) + references/
    form-compile/         SKILL.md + scripts/ (Python)
  hooks/                  хук журнала правок выгрузки (Claude Code)
```

## Авторы скиллов

- `onec-bsl`, `onec-extension-structure`, `form-compile` — Ivan Razhevy
- `1c-cli` и хук — Victor
