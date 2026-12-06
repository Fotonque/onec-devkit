# Linux: публикация и установка расширения

> Раздел написан по коду скриптов и документации платформы. На Linux этот скилл
> ещё не прогонялся целиком — если что-то не совпадёт, пришлите issue/PR.

## Что где лежит

```
/opt/1cv8/x86_64/<версия>/bin/     ibsrv, ibcmd, ibcmd-серверные утилиты
/opt/1cv8/conf/                    nethasp.ini и прочее
```

`common.py` ищет платформу сам (`/opt/1cv8/x86_64/*`, `/opt/1cv8/i386/*`, `/opt/1cv8/*`),
либо путь задаётся явно:

```bash
export 1C_PLATFORM_BIN=/opt/1cv8/x86_64/8.3.27.1859/bin
# или
--platform-bin /opt/1cv8/x86_64/8.3.27.1859/bin
```

## Установка расширения в файловую базу

То же, что на Windows, — `ibcmd` кроссплатформенный:

```bash
python3 scripts/deploy.py --db /srv/1c/bases/mybase --user "<пользователь>"
```

Требования: монопольный доступ к базе (остановите `ibsrv` и клиентов), каталог базы
доступен на запись пользователю, от которого запускается команда.

## Публикация через ibsrv

```bash
python3 scripts/publish.py start --db /srv/1c/bases/mybase --port 8314 --user "<пользователь>"
python3 scripts/agent.py ping --url http://127.0.0.1:8314 --user "<пользователь>"
python3 scripts/publish.py stop
```

Скрипт создаёт в каталоге данных (`~/.1c-agent-data` или `--data-dir`) файл
`publication.yaml` и запускает:

```
ibsrv --data=<каталог данных> --config=<publication.yaml>
      [--direct-regport=<порт>] [--direct-range=<диапазон>]
```

Порты `1541` и `1560–1591` занимает первый экземпляр; второму задайте свои:

```bash
python3 scripts/publish.py start --db <база> --port 8315 \
    --direct-regport 1544 --direct-range 1562:1593
```

## systemd

`publish.py` запускает процесс и пишет pid-файл — для постоянной эксплуатации
удобнее отдать `ibsrv` под systemd. Сначала один раз сгенерируйте конфигурацию:

```bash
python3 scripts/publish.py start --db /srv/1c/bases/mybase --port 8314 --data-dir /var/lib/1c-agent
python3 scripts/publish.py stop
```

Затем юнит `/etc/systemd/system/1c-agent.service`:

```ini
[Unit]
Description=1C standalone server (agent-data HTTP)
After=network.target

[Service]
Type=simple
User=1c-agent
Group=1c-agent
WorkingDirectory=/var/lib/1c-agent
ExecStart=/opt/1cv8/x86_64/8.3.27.1859/bin/ibsrv \
    --data=/var/lib/1c-agent --config=/var/lib/1c-agent/publication.yaml
Restart=always
RestartSec=5
StandardOutput=append:/var/lib/1c-agent/ibsrv.log
StandardError=append:/var/lib/1c-agent/ibsrv.log

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now 1c-agent
curl -u "<пользователь>:" http://127.0.0.1:8314/hs/agent/ping
```

## Особенности

- Порты > 1024 — root не нужен, хватает обычного пользователя.
- Каталог базы должен быть доступен сервисному пользователю на запись: 1С создаёт
  рядом служебные файлы блокировок.
- Обратные слэши в коде не используются; пути в `publication.yaml` пишутся как есть.
- Если включён SELinux/AppArmor, разрешите сервису чтение/запись каталога базы и
  сетевой listen на выбранном порту.
- Один `ibsrv` на машину — обычная практика; несколько экземпляров разводятся портами
  `--direct-regport` / `--direct-range` и разными `--data-dir`.

## Клиент-серверная база на Linux

Если нужна публикация серверной ИБ (кластер + `rphost`), используется не `ibsrv`,
а веб-сервер с модулем 1С: Apache/nginx + `wsap24.so` и `default.vrd` — логика та же,
что в `windows.md`, отличается только имя модуля и пути к платформе.
