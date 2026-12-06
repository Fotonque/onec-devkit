# Публикация серверной ИБ: Windows (Apache + wsap24.dll)

Классическая веб-публикация нужна, когда база живёт в кластере серверов 1С
(клиент-серверный вариант) и нужно, чтобы HTTP-сервис работал **параллельно**
с Конфигуратором и клиентами. Автономный сервер `ibsrv` так не умеет — он
держит файловую базу монопольно.

## Что требуется

- Apache 2.4 (Windows-сборка Apache Lounge подходит), распакованный в любой каталог.
- `wsap24.dll` из `<платформа>\bin` — модуль 1С для Apache.
- Действующая публикация в `default.vrd`.

## Конфиг Apache

```apache
ServerRoot "<...>/Apache24"
Listen 127.0.0.1:8080
ServerName localhost
PidFile "<...>/run/httpd.pid"
ErrorLog "<...>/run/error.log"
LogLevel warn

LoadModule authz_core_module modules/mod_authz_core.so
LoadModule authz_host_module modules/mod_authz_host.so
LoadModule alias_module        modules/mod_alias.so
LoadModule dir_module          modules/mod_dir.so
LoadModule _1cws_module "<платформа>\bin\wsap24.dll"

DocumentRoot "<...>/web/pub"

Alias "/<имя>" "<...>/web/pub/<имя>/"
<Directory "<...>/web/pub/<имя>/">
	AllowOverride All
	Options None
	Require all granted
	SetHandler 1c-application
	ManagedApplicationDescriptor "<...>/web/pub/<имя>/default.vrd"
</Directory>
```

Важные детали, на которых легко потерять время:

- имя модуля именно **`_1cws_module`**; с `wsap24_module` Apache отвечает
  «Can't locate API module structure».
- MPM в Windows-сборке статический — отдельный `mpm_winnt` грузить не нужно.
- без директивы **`ManagedApplicationDescriptor`** запросы отдают 404
  «Ошибка при работе с ресурсом», даже если `SetHandler` указан.
- в `LoadModule` и путях используйте прямые слэши или экранируйте обратные.

## default.vrd

```xml
<?xml version="1.0" encoding="UTF-8"?>
<point xmlns="http://v8.1c.ru/8.2/virtual-resource-system"
       xmlns:xs="http://www.w3.org/2001/XMLSchema"
       xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
       base="/<имя>"
       ib="Srvr=&quot;localhost&quot;;Ref=&quot;<имя ИБ>&quot;;"
       version="8.3.27.1859">
	<standardOdata enable="true" reuseSessions="autouse" sessionMaxAge="20"/>
	<httpServices publishByDefault="true" publishExtensionsByDefault="true"/>
</point>
```

- `ib` — строка подключения: `Srvr` (имя кластера/сервера), `Ref` (имя ИБ в кластере);
  для файловой базы — `File="..."`.
- `publishExtensionsByDefault="true"` обязателен, иначе HTTP-сервис расширения не виден (503).

## PATH и зависимости

`wsap24.dll` подгружает библиотеки платформы по системному `PATH`. Добавьте
`<платформа>\bin` в **системный** PATH (Machine), иначе Apache не загрузит модуль:

```powershell
[Environment]::SetEnvironmentVariable('PATH',
  "C:\Program Files\1cv8\8.3.27.1859\bin;" + [Environment]::GetEnvironmentVariable('PATH','Machine'),
  'Machine')
```

## Установка расширения в серверную ИБ

`deploy.py` рассчитан на файловые базы (`ibcmd --database-path`). Для серверной ИБ:

```powershell
1cv8.exe DESIGNER /S"<сервер>\<ИБ>" /N"<пользователь>" /P"<пароль>" `
    /LoadConfigFromFiles "<каталог скилла>\extension" -Extension "АгентДанных" `
    /Out"load-ext.log" /DumpResult"load-ext.res"

1cv8.exe DESIGNER /S"<сервер>\<ИБ>" /N"<пользователь>" /P"<пароль>" `
    /UpdateDBCfg -Extension "АгентДанных" /Out"update.log" /DumpResult"update.res"
```

`DumpResult` = `0` — успех. `UpdateDBCfg` требует монопольного доступа: остановите
веб-публикацию и завершите сеансы (`rac session --cluster=<uuid> list|terminate`).

## Запуск как службы Windows

```powershell
New-Service -Name 'Apache2.4' -StartupType Automatic `
  -BinaryPathName '"<...>\httpd.exe" -k runservice -n "Apache2.4" -f "<...>\conf\httpd.conf"'
sc.exe config "Apache2.4" depend= "1C:Enterprise 8.3 Server Agent (x86-64)"
sc.exe failure "Apache2.4" reset= 86400 actions= restart/60000/restart/60000/restart/60000
Start-Service "Apache2.4"
```

`httpd.exe -k install` на некоторых машинах падает с «Failed to open the Windows
service manager (OS 5)» даже под администратором — тогда используйте `New-Service`,
как выше.

Зависимость от службы агента 1С гарантирует порядок старта: при `Start-Service Apache2.4`
Windows сначала поднимет агент.

## Проверка

```powershell
Invoke-WebRequest "http://127.0.0.1:8080/<имя>/hs/agent/ping" -UseBasicParsing
Invoke-WebRequest "http://127.0.0.1:8080/<имя>/" -UseBasicParsing
Invoke-WebRequest "http://127.0.0.1:8080/<имя>/odata/standard.odata/" -UseBasicParsing
```

Первый запрос после перезапуска агента 1С может занять 20–30 секунд (старт сеанса).
