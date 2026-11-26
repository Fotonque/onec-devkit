# Structure DSL v1

## Purpose

Use `extension.structure.1cdsl` to compactly describe the structure of a 1C extension for downstream generation of extension files.

Delimiter: `§`

Forbidden in values: `§`

## Top-Level Format

```text
#schema§1
#extension§ExtensionName§ExtensionSynonym§Prefix

[Subsystems]
@Name§Synonym§origin§extendedUuid
content:
ObjectType.ObjectName

[CommonModules]
Name§Synonym§origin§extendedUuid§flags

[Enums]
@Name§Synonym§origin§extendedUuid
values:
Name§Synonym

[Constants]
Name§Synonym§Type

[DefinedTypes]
Name§Synonym§TypeList

[ScheduledJobs]
Name§Synonym

[CommonTemplates]
Name§Synonym§TemplateKind

[Catalogs]
@Name§Synonym§origin§extendedUuid
attrs:
Name§Synonym§Type§Required
tabs:
TabularSectionName§Synonym§origin
  Name§Synonym§Type§Required
forms:
Name§Synonym§origin
extended_attrs:
Name§AttrUUID§BaseType§ExtendType
bsp:
SubsystemName
print_forms:
Представление печатной формы

[Documents]
@Name§Synonym§origin§extendedUuid
attrs:
...
tabs:
...
forms:
...
bsp:
SubsystemName
print_forms:
Представление печатной формы

[DataProcessors]
@Name§Synonym§origin§extendedUuid
attrs:
...
forms:
...
layouts:
Name§Synonym§LayoutKind§origin
bsp:
SubsystemName

[Reports]
@Name§Synonym§origin§extendedUuid
attrs:
...
forms:
...
layouts:
Name§Synonym§LayoutKind§origin
bsp:
SubsystemName

[InformationRegisters]
@Name§Synonym§origin§extendedUuid§recordingMode§periodicity
registrars:
DocumentRef.DocumentName
dims:
...
resources:
...
attrs:
...
forms:
...

[AccumulationRegisters]
@Name§Synonym§origin§extendedUuid§registerType
registrars:
...
dims:
...
resources:
...
attrs:
...
forms:
...

[HttpServices]
@Name§Synonym§RootURL
routes:
URLTemplate§HTTPMethod§HandlerName
```

## Sections (use in this order)

- `[Subsystems]`
- `[CommonModules]`
- `[Enums]`
- `[Constants]`
- `[DefinedTypes]`
- `[ScheduledJobs]`
- `[CommonTemplates]`
- `[Catalogs]`
- `[Documents]`
- `[DataProcessors]`
- `[Reports]`
- `[InformationRegisters]`
- `[AccumulationRegisters]`
- `[HttpServices]`

## Prefix Rules

**All new top-level objects must carry the extension prefix.**

| Object | Example |
|---|---|
| New catalog | `ЗН_Автомобили` |
| New document | `ЗН_ЗаказНаряд` |
| New register | `ЗН_ИсторияПробегаАвтомобиля` |
| Constant | `ЗН_КонтрагентПоУмолчанию` |
| Defined type | `ЗН_Модель` |
| Scheduled job | `ЗН_РегламентноеЗадание1` |
| Common template | `ЗН_Макет` |
| Common module | `ЗН_РаботаСДанными` |
| Subsystem (new) | `ЗН_МояПодсистема` |
| Enum (new) | `ЗН_СтатусЗаказа` |

**Nested objects** (attrs, dims, resources, tabular sections) inside **new** top-level objects: **no prefix**.

**Nested objects** (attrs) inside **borrowed** top-level objects: **with prefix** (they are new objects added to an inherited object).

**Synonyms never contain the prefix.**

## Synonyms

Synonyms are human-readable labels. Never include the extension prefix in a synonym.

Correct: `@ЗН_Автомобили§Автомобили§new§-`
Wrong: `@ЗН_Автомобили§ЗН_ Автомобили§new§-`

## Enums

Line format:

```text
@Name§Synonym§origin§extendedUuid
values:
Name§Synonym
```

Rules:

- Each enum value is `Имя§Синоним` on its own line under `values:`.
- Reference in attrs as: `EnumRef.ЗН_СтатусЗаказа`.

Example:

```text
[Enums]
@ЗН_СтатусЗаказа§Статус заказа§new§-
values:
НаРассмотрении§На рассмотрении
ВРаботе§В работе
Выполнен§Выполнен
Отменен§Отменен
```

## BSP Subsystems

Use `bsp:` inside an object to connect it to standard BSP subsystems. Put one subsystem name per line.

Supported values:

```text
ПодключаемыеКоманды
РаботаСФайлами
ДополнительныеРеквизитыИСведения
Печать
ИнтеграцияС1СДокументооборотом
```

Rules:

- `bsp:` is valid on catalogs, documents, data processors, reports.
- If `print_forms:` is declared, `Печать` is implied — no need to duplicate it in `bsp:`.
- For attached files, connect `РаботаСФайлами`; do not create a custom tabular section for file binaries unless the user explicitly rejects BSP attached files.
- If in the task it is not said which subsystems to connect, ask the user.

Example:

```text
@ЗН_ЗаказНаряд§Заказ-Наряд§new§-
attrs:
...
bsp:
ПодключаемыеКоманды
РаботаСФайлами
ДополнительныеРеквизитыИСведения
print_forms:
Заказ-наряд
Акт выполненных работ
```

## Print Forms

Use `print_forms:` inside an object to declare print form presentations.

```text
print_forms:
Представление печатной формы
```

Rules:

- Each line is the human-readable presentation of the print form.
- The build script derives the identifier automatically: strips spaces/separators, converts to PascalCase, prepends the extension prefix.
- The layout name equals the identifier.
- `print_forms:` implies `Печать` in `bsp:` — no need to list it separately.
- The layout is added to the object's `layouts:` automatically by the build script; don't declare it manually.

Example:

```text
print_forms:
Заказ-наряд
Акт выполненных работ
```

Generates identifiers: `ЗН_ЗаказНаряд`, `ЗН_АктВыполненныхРабот`.

## Constants

Line format:

```text
Name§Synonym§Type
```

Rules:

- `Type` uses the same compact type notation as `attrs:` fields.
- The build script **automatically generates** a `FunctionalOption` with the same name and `Location → Constant.Name`. No need to declare it in the DSL.
- FunctionalOption and Constant appear in `ChildObjects` in that order (FO first, then Constant).

Example:

```text
[Constants]
ЗН_КонтрагентПоУмолчанию§Контрагент по умолчанию§CatalogRef.Контрагенты
ЗН_НаценкаПоУмолчанию§Наценка по умолчанию§Number(5,2)
```

## Defined Types

Line format:

```text
Name§Synonym§TypeList
```

Rules:

- `TypeList` is a comma-separated list of types, same notation as `attrs:`.
- A defined type **cannot** be part of a composite type. Use `DefinedType.Name` as a standalone type in attrs.
- In attrs, reference it as: `Модель§Модель§DefinedType.ЗН_Модель§false`

Example:

```text
[DefinedTypes]
ЗН_Модель§Модель§CatalogRef.Модели,CatalogRef.МоделиГрузовиков
```

Usage in attrs:

```text
@Автомобили§Автомобили§new§-
attrs:
Модель§Модель§DefinedType.ЗН_Модель§false
```

## Scheduled Jobs

Line format:

```text
Name§Synonym
```

Rules:

- The build script **automatically generates** a common module named `{Prefix}РегламентныеЗадания` (server-only) if the extension has any scheduled jobs. No need to declare it in `[CommonModules]`.
- The `MethodName` is set to `{Prefix}РегламентныеЗадания.{JobName}`.
- Schedule is left at defaults — the developer configures it manually in the configurator.

Example:

```text
[ScheduledJobs]
ЗН_РегламентноеЗадание1§Регламентное задание 1
ЗН_ОчисткаСтарыхДанных§Очистка старых данных
```

## Common Templates

Line format:

```text
Name§Synonym§TemplateKind
```

Common `TemplateKind` values:

```text
SpreadsheetDocument
DataCompositionSchema
TextDocument
HTMLDocument
BinaryData
```

Rules:

- The build script creates a placeholder metadata XML file. Content is filled by the developer in the configurator.
- Object-level templates (for reports, processors, etc.) use the same `TemplateKind` values and are declared in the object's `layouts:` subsection.

Example:

```text
[CommonTemplates]
ЗН_Макет§Макет§SpreadsheetDocument
ЗН_СхемаАнализа§Схема анализа§DataCompositionSchema
```

## Auto-Generated Roles

Roles are **not declared in the DSL**. The build script automatically generates role XML and `Rights.xml` for every `new` object.

| Section | Flavour | Role name | Key rights |
|---|---|---|---|
| Catalogs | read | `Prefix_ЧтениеName` | Read, View, InputByString |
| Catalogs | write | `Prefix_ДобавлениеИзменениеName` | Read, Insert, Update, View, Edit, InteractiveInsert, InteractiveSetDeletionMark, InteractiveClearDeletionMark, InputByString |
| Documents | read | `Prefix_ЧтениеName` | Read, View, InputByString |
| Documents | write | `Prefix_ДобавлениеИзменениеName` | Full document rights + Posting/UndoPosting + rights on linked AccumulationRegisters |
| InformationRegisters (independent) | read | `Prefix_ЧтениеName` | Read, View |
| InformationRegisters (independent) | write | `Prefix_ДобавлениеИзменениеName` | Read, Insert, Update, View, Edit |
| InformationRegisters (recorder) | read | `Prefix_ЧтениеName` | Read, View |
| InformationRegisters (recorder) | write | `Prefix_ДобавлениеИзменениеName` | Read, Update, View, Edit |
| AccumulationRegisters | read | `Prefix_ЧтениеName` | Read, Update, View, Edit |
| AccumulationRegisters | — | *(no write role)* | Rights bundled into registrar document write role |
| Reports | use | `Prefix_ИспользованиеName` | Use, View |
| DataProcessors | use | `Prefix_ИспользованиеName` | Use, View |
| Subsystems (new) | view | `Prefix_ПросмотрПодсистемыName` | View on Subsystem |
| CommonModules | — | *(no role)* | — |
| Constants | — | *(no role)* | — |
| DefinedTypes | — | *(no role)* | — |
| ScheduledJobs | — | *(no role)* | — |
| CommonTemplates | — | *(no role)* | — |

Every role's `Rights.xml` also includes `Configuration.ExtensionName` with all client access rights.

## Subsystems

```text
@Name§Synonym§origin§extendedUuid
content:
ObjectType.ObjectName
```

- `borrowed` → `ObjectBelonging=Adopted`, no synonym, UUID required.
- `new` → full synonym, `-` as UUID.
- Only `new` subsystems get an auto-generated `ПросмотрПодсистемы` role.
- Objects in `content:` use `ObjectType.ObjectName` format.

## Extended Attrs (borrowed objects only)

```text
extended_attrs:
Name§AttrUUID§BaseType§ExtendType
```

- Only on `borrowed` objects.
- `AttrUUID` must be a real UUID from the base config dump.

## Forms

```text
Name§Synonym§new
Name§Synonym§borrowed§FormUUID
```

- `borrowed` forms only on `borrowed` objects.

## Layouts

```text
layouts:
Name§Synonym§LayoutKind§origin
```

All layouts are specified explicitly. Script creates placeholder metadata; developer fills content via configurator.

Common `LayoutKind` values: `DataCompositionSchema`, `SpreadsheetDocument`, `TextDocument`, `HTMLDocument`, `BinaryData`.

## Common Values

`origin`: `new` | `borrowed`  
`extendedUuid`: `-` (new) | explicit UUID (borrowed) | `auto` (tool-resolved)  
`Required`: `true` | `false`

## Types

```text
String(250), Number(15,2), Boolean, Date
CatalogRef.Name, DocumentRef.Name, EnumRef.Name
DefinedType.Name, ValueStorage
```

Composite (comma-separated, not allowed with DefinedType): `CatalogRef.Модели,String(10)`

## Common Module Flags

```text
Name§Synonym§origin§extendedUuid§flags
```

Flags: `client`, `server`, `externalConnection`, `global`, `call`, `privileged`

## Information Registers

```text
@Name§Synonym§origin§extendedUuid§recordingMode§periodicity
```

`recordingMode`: `independent` | `recorder`  
`periodicity`: `none` | `second` | `day` | `month` | `quarter` | `year`

## Accumulation Registers

```text
@Name§Synonym§origin§extendedUuid§registerType
```

`registerType`: `balances` | `turnovers`

## HTTP Services

```text
[HttpServices]
@Name§Synonym§RootURL
routes:
URLTemplate§HTTPMethod§HandlerName
```

Header fields: `Name` — имя объекта (с префиксом), `Synonym` — синоним, `RootURL` — корневой URL (напр. `/api/v1`).

Route format: `URLTemplate§HTTPMethod§HandlerName`

- `URLTemplate` — шаблон URL, может содержать параметры: `/orders/{id}`.
- `HTTPMethod` — один из: `GET`, `POST`, `PUT`, `DELETE`, `PATCH`, `HEAD`, `OPTIONS`.
- `HandlerName` — имя функции-обработчика в `Module.bsl`.
- Несколько методов на одном URL-шаблоне — несколько строк с одинаковым первым полем.

Build script generates:
- `HttpServices/{Name}.xml` — metadata с urlTemplates и httpMethods.
- `HttpServices/{Name}/Ext/Module.bsl` — заглушки `Функция HandlerName(Запрос) Экспорт`, возвращающие HTTP 200 с пустым JSON.

HTTP services всегда `new`.

Example:

```text
[HttpServices]
@ЗН_ЗаказыAPI§Заказы API§/api/zn/v1
routes:
/orders§GET§GetOrders
/orders§POST§CreateOrder
/orders/{id}§GET§GetOrder
/orders/{id}§PUT§UpdateOrder
/orders/{id}§DELETE§DeleteOrder
```

## Full Example

```text
#schema§1
#extension§ЗаказНарядРасширение§Расширение Заказ-Наряд§ЗН_

[Subsystems]
@ПодключаемыеОтчетыИОбработки§Подключаемые отчеты и обработки§borrowed§7795348b-2f52-47f7-bf00-e11e5e795a43
content:
Report.ЗаказНарядыЗаМесяц

@ТестоваяПодсистема§Тестовая подсистема§new§-
content:
Document.ЗаказНаряд
Catalog.Автомобили

[CommonModules]
ЗН_РаботаСДанными§Работа с данными ЗН§new§-§server,call

[Enums]
@ЗН_СтатусЗаказа§Статус заказа§new§-
values:
НаРассмотрении§На рассмотрении
ВРаботе§В работе
Выполнен§Выполнен
Отменен§Отменен

[Constants]
ЗН_КонтрагентПоУмолчанию§Контрагент по умолчанию§CatalogRef.Контрагенты

[DefinedTypes]
ЗН_Модель§Модель§CatalogRef.Модели,CatalogRef.МоделиГрузовиков

[ScheduledJobs]
ЗН_РегламентноеЗадание1§Регламентное задание 1

[CommonTemplates]
ЗН_Макет§Макет§SpreadsheetDocument

[Catalogs]
@Контрагенты§Контрагенты§borrowed§fc7f2110-0dc5-485e-8a6e-66d4c359601f
attrs:
ЗН_Автомобиль§Автомобиль§CatalogRef.Автомобили§false
forms:
ФормаЭлемента§Форма элемента§borrowed§f62c274d-ddd3-4e6a-9e13-72225e420db5

@Номенклатура§Номенклатура§borrowed§9a99d72d-7720-4f3b-8e24-fbb57e1ebb91
attrs:
forms:
extended_attrs:
ЕдиницаИзмерения§6edc4e9e-e66c-44ff-aedc-4492b99752de§CatalogRef.ЕдиницыИзмерения§String(100)

@ЗН_Автомобили§Автомобили§new§-
attrs:
ГосНомер§Гос. номер§String(20)§true
Модель§Модель§DefinedType.ЗН_Модель§false
forms:
ФормаЭлемента§Форма элемента§new
ФормаСписка§Форма списка§new
ФормаВыбора§Форма выбора§new
bsp:
ПодключаемыеКоманды
РаботаСФайлами
ДополнительныеРеквизитыИСведения

[Documents]
@ЗН_ЗаказНаряд§Заказ-Наряд§new§-
attrs:
Контрагент§Контрагент§CatalogRef.Контрагенты§true
Автомобиль§Автомобиль§CatalogRef.Автомобили§true
СтатусЗаказа§Статус заказа§EnumRef.ЗН_СтатусЗаказа§false
tabs:
Товары§Товары§new
  Номенклатура§Номенклатура§CatalogRef.Номенклатура§true
  Количество§Количество§Number(15,3)§true
forms:
ФормаДокумента§Форма документа§new
ФормаСписка§Форма списка§new
bsp:
ПодключаемыеКоманды
РаботаСФайлами
ДополнительныеРеквизитыИСведения
print_forms:
Заказ-наряд
Акт выполненных работ

[Reports]
@ЗН_ЗаказНарядыЗаМесяц§Заказ-Наряды за месяц§new§-
attrs:
forms:
ОсновнаяФорма§Основная форма§new
layouts:
ОсновнаяСхема§Основная схема§DataCompositionSchema§new
bsp:
ПодключаемыеКоманды

[DataProcessors]
@ЗН_ЗагрузкаТоваровВЗаказНаряд§Загрузка товаров в Заказ-Наряд§new§-
attrs:
forms:
ОсновнаяФорма§Основная форма§new
layouts:
ПечатнаяФорма§Печатная форма§SpreadsheetDocument§new

[InformationRegisters]
@ЗН_ИсторияПробегаАвтомобиля§История пробега автомобиля§new§-§recorder§day
registrars:
DocumentRef.ЗН_ЗаказНаряд
dims:
Автомобиль§Автомобиль§CatalogRef.ЗН_Автомобили§true
resources:
Пробег§Пробег§Number(10,0)§false
attrs:
forms:

[AccumulationRegisters]
@ЗН_РасчетыСПокупателями§Расчеты с покупателями§new§-§turnovers
registrars:
DocumentRef.ЗН_ЗаказНаряд
dims:
Контрагент§Контрагент§CatalogRef.Контрагенты§true
resources:
Сумма§Сумма§Number(15,2)§false
attrs:
forms:

[HttpServices]
@ЗН_ЗаказыAPI§Заказы API§/api/zn/v1
routes:
/orders§GET§GetOrders
/orders§POST§CreateOrder
/orders/{id}§GET§GetOrder
/orders/{id}§PUT§UpdateOrder
/orders/{id}§DELETE§DeleteOrder
```
