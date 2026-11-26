# Хранилище конфигурации из командной строки

## Подключение к хранилищу

Добавляется к обычной строке подключения к базе:

```
/ConfigurationRepositoryF "tcp://srv:1542/RepoName"   (или "\\share\repo", "D:\Repo")
/ConfigurationRepositoryN "РепоПользователь"
/ConfigurationRepositoryP "пароль"
```

Через обёртку эти ключи подставляет `1c.ps1 -WithRepo` из `.claude/1c/config.json`
(`repository`, а для расширения `-RepoExtension <имя>` — `extensions.<имя>.repository`).

Для работы с хранилищем расширения добавляй `-Extension <имя>` к каждой команде:

```powershell
scripts\1c.ps1 -WithRepo -RepoExtension Доработки /ConfigurationRepositoryUpdateCfg -Extension Доработки -force
```

## Команды

### Создание / подключение / отключение
```
/ConfigurationRepositoryCreate [-AllowConfigurationChanges -ChangesAllowedRule <rule> -ChangesNotRecommendedRule <rule>] [-NoBind]
/ConfigurationRepositoryBindCfg [-forceBindAlreadyBindedUser] [-forceReplaceCfg]
/ConfigurationRepositoryUnbindCfg [-force]
```
- `-forceReplaceCfg` — заменить конфигурацию базы конфигурацией хранилища
  (без него при расхождении будет ошибка). Деструктивно — только с согласия.
- `-forceBindAlreadyBindedUser` — если этот пользователь хранилища уже подключён
  к другой базе.

### Получение изменений
```
/ConfigurationRepositoryUpdateCfg [-v <версия>] [-revised] [-force] [-objects <list.xml>]
/UpdateDBCfg
```
- `-revised` — получать и захваченные объекты.
- `-force` — подтверждать получение новых объектов / удаление существующих.
- Без `-objects` — вся конфигурация.

### Захват / отмена захвата
```
/ConfigurationRepositoryLock   [-objects <list.xml>] [-revised]
/ConfigurationRepositoryUnLock [-objects <list.xml>] [-force]
```
- `-revised` при захвате — сразу получить последние версии захватываемых объектов.
- `-force` при отмене — отменить захват даже если объекты изменены локально
  (изменения будут потеряны).

### Помещение
```
/ConfigurationRepositoryCommit [-objects <list.xml>] [-comment "текст"] [-keepLocked] [-force]
```
- `-keepLocked` — оставить объекты захваченными.
- `-force` — при ссылках на незахваченные новые объекты: удалять/помещать
  ссылки автоматически. Без согласия не использовать.
- Многострочный комментарий: несколько `-comment` подряд.

### Выгрузка / история
```
/ConfigurationRepositoryDumpCfg <file.cf> [-v <версия>]          версия хранилища в cf (по умолчанию последняя)
/ConfigurationRepositoryReport <report.mxl|.txt> [-NBegin <n>] [-NEnd <n>] [-GroupByObject] [-GroupByComment]
/ConfigurationRepositorySetLabel -v <версия> -name "метка" [-comment "текст"]
/ConfigurationRepositoryClearCache / ClearLocalCache / ClearGlobalCache
```
- Отчёт удобнее читать в `.txt` (для mxl нужен табличный документ).

### Пользователи хранилища (администратор хранилища)
```
/ConfigurationRepositoryAddUser -User <имя> -Pwd <пароль> -Rights <ReadOnly|LockObjects|ManageConfigurationVersions|Administration> [-RestoreDeletedUser]
/ConfigurationRepositoryCopyUsers -Path <другое хранилище> -User <> -Pwd <> [-RestoreDeletedUser]
```

## Формат списка объектов (-objects)

XML, UTF-8:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Objects xmlns="http://v8.1c.ru/8.3/config/objects" version="1.0">
  <Configuration includeChildObjects="false"/>
  <Object fullName="Справочник.Номенклатура" includeChildObjects="true"/>
  <Object fullName="ОбщийМодуль.ОбщегоНазначения" includeChildObjects="false"/>
  <Object fullName="Документ.РеализацияТоваров.Форма.ФормаДокумента"/>
</Objects>
```

- `<Configuration/>` — корень конфигурации (нужен при добавлении новых объектов
  верхнего уровня: свойства «состава» хранятся в корне).
- `fullName` — русские имена типов метаданных, как в «Полное имя» в Конфигураторе.
- `includeChildObjects="true"` — вместе с подчинёнными (формы, макеты, команды).

Генерация из списка полных имён — `scripts/New-ObjectsList.ps1`.

## Типовые сценарии

**Взять задачу в работу:**
1. `UpdateCfg -force` + `UpdateDBCfg` — получить свежую версию.
2. `Dump-Config.ps1` — обновить выгрузку (инкрементально).
3. `Lock -objects list.xml -revised` — захватить объекты, которые будут меняться.

**Поместить доработку в хранилище:**
1. До загрузки в базу собери список объектов из журнала правок
   (`New-ObjectsList.ps1 -FromJournal [-Extension Имя]`) и захвати их (`Lock`),
   если ещё не захвачены — незахваченный объект платформа изменить не даст.
2. Загрузи правки: `Load-Changed.ps1 [-Extension Имя] -UpdateDB`.
3. Покажи пользователю объекты и комментарий → после подтверждения
   `Commit -objects list.xml -comment "..."`.

**Получить чужие изменения из хранилища в выгрузку:**
1. `UpdateCfg -force` + `UpdateDBCfg`.
2. `Dump-Config.ps1` — выгрузит только изменившееся.

## Каталоги выгрузки → типы метаданных

| Каталог | Тип |
|---|---|
| Catalogs | Справочник |
| Documents | Документ |
| CommonModules | ОбщийМодуль |
| DataProcessors | Обработка |
| Reports | Отчет |
| InformationRegisters | РегистрСведений |
| AccumulationRegisters | РегистрНакопления |
| AccountingRegisters | РегистрБухгалтерии |
| CalculationRegisters | РегистрРасчета |
| ChartsOfCharacteristicTypes | ПланВидовХарактеристик |
| ChartsOfAccounts | ПланСчетов |
| ChartsOfCalculationTypes | ПланВидовРасчета |
| BusinessProcesses | БизнесПроцесс |
| Tasks | Задача |
| Enums | Перечисление |
| Constants | Константа |
| CommonForms | ОбщаяФорма |
| CommonTemplates | ОбщийМакет |
| CommonPictures | ОбщаяКартинка |
| CommonCommands | ОбщаяКоманда |
| CommonAttributes | ОбщийРеквизит |
| Roles | Роль |
| Subsystems | Подсистема |
| ExchangePlans | ПланОбмена |
| FilterCriteria | КритерийОтбора |
| EventSubscriptions | ПодпискаНаСобытие |
| ScheduledJobs | РегламентноеЗадание |
| SessionParameters | ПараметрСеанса |
| FunctionalOptions | ФункциональнаяОпция |
| FunctionalOptionsParameters | ПараметрФункциональныхОпций |
| DefinedTypes | ОпределяемыйТип |
| SettingsStorages | ХранилищеНастроек |
| XDTOPackages | ПакетXDTO |
| WebServices | WebСервис |
| HTTPServices | HTTPСервис |
| WSReferences | WSСсылка |
| Styles | Стиль |
| StyleItems | ЭлементСтиля |
| Languages | Язык |
| DocumentJournals | ЖурналДокументов |
| DocumentNumerators | НумераторДокументов |
| Sequences | Последовательность |
| CommandGroups | ГруппаКоманд |
| ExternalDataSources | ВнешнийИсточникДанных |
| Bots | Бот |
| IntegrationServices | СервисИнтеграции |
