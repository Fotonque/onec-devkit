#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Публикация файловой ИБ на автономном сервере 1С (ibsrv) и управление им.

Автономный сервер содержит встроенный веб-сервер: не нужны IIS/Apache и права
администратора. Публикуются:
  * HTTP-сервис расширения «АгентДанных»:  <url>/hs/agent/...   (Basic auth);
  * стандартный интерфейс OData:          <url>/odata/standard.odata/ (Basic auth);
  * веб-клиент:                           <url>/

Примеры:
    python publish.py start --db "<каталог файловой ИБ>" --port 8314
    python publish.py start --db "<каталог файловой ИБ>" --port 8314 --user "<пользователь>"
    python publish.py status --data-dir "<каталог данных ibsrv>"
    python publish.py stop

Пока сервер запущен, база занята им: другие процессы (Конфигуратор, файловый
клиент) не смогут её открыть. Остановите сервер перед работой с базой напрямую.
"""

import argparse
import os
import subprocess
import sys
import time

import common


def publication_yaml(db, port, address, base, service_name, service_root):
    base_path = base if base.startswith("/") else "/" + base
    lines = [
        "server:",
        "  address: %s" % address,
        "  port: %d" % port,
        "database:",
        "  path: %s" % db,
        "infobase:",
        "  name: agent",
        "  distribute-licenses: yes",
        "http:",
        "  - base: %s" % base_path,
        "    odata:",
        "      publish: yes",
        "    http-services:",
        "      service:",
        "        - name: %s" % service_name,
        "          root: %s" % service_root,
        "          publish: true",
        "",
    ]
    return "\n".join(lines)


def cmd_start(args):
    db = os.path.abspath(args.db)
    if not os.path.isdir(db):
        raise SystemExit("каталог базы не найден: %s" % db)
    data_dir = os.path.abspath(args.data_dir)
    os.makedirs(data_dir, exist_ok=True)

    if common.server_running(data_dir):
        print("автономный сервер уже запущен для %s — перезапускаю" % data_dir)
        common.stop_server(data_dir)

    ibsrv = common.find_ibsrv(args.platform_bin)
    cfg_path = os.path.join(data_dir, "publication.yaml")
    with open(cfg_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(publication_yaml(db, args.port, args.address, args.base,
                                 args.service_name, args.service_root))
    print("конфигурация публикации: %s" % cfg_path)

    log_path = os.path.join(data_dir, "ibsrv.log")
    log = open(log_path, "wb")
    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    cmd = [ibsrv, "--data=" + data_dir, "--config=" + cfg_path]
    if getattr(args, "direct_regport", None):
        cmd.append("--direct-regport=%d" % args.direct_regport)
    if getattr(args, "direct_range", None):
        cmd.append("--direct-range=%s" % args.direct_range)
    proc = subprocess.Popen(
        cmd, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        creationflags=creationflags)
    common.write_pid_file(data_dir, proc.pid)
    print("ibsrv запущен: pid=%d, лог: %s" % (proc.pid, log_path))

    if not common.wait_port(args.address, args.port, timeout=args.timeout):
        print("сервер не открыл порт %s:%d за %d c — смотрите %s"
              % (args.address, args.port, args.timeout, log_path))
        return 1

    root = "http://%s:%d%s/" % (args.address, args.port,
                                args.base.rstrip("/") if args.base not in ("", "/") else "")
    print("")
    print("Публикация готова:")
    print("  веб-клиент:        %s" % root)
    print("  HTTP-сервис:       %shs/agent/  (ping, info, query, write, delete, odata, eval)" % root)
    print("  OData:             %sodata/standard.odata/" % root)
    print("")
    if args.user:
        print("Пользователь для Basic auth: %s%s" % (args.user, " (пароль задан)" if args.password else " (пароль пустой)"))
        print("Пример: python agent.py ping --url %s --user \"%s\"%s"
              % (root.rstrip("/"), args.user,
                 (" --password \"%s\"" % args.password) if args.password else ""))
    else:
        print("Если в базе заданы пользователи, передайте --user/--password в agent.py")
    return 0


def cmd_stop(args):
    data_dir = os.path.abspath(args.data_dir)
    ok = common.stop_server(data_dir)
    return 0 if ok else 1


def cmd_status(args):
    data_dir = os.path.abspath(args.data_dir)
    pid = common.server_running(data_dir)
    if pid:
        print("сервер запущен: pid=%d, каталог данных %s" % (pid, data_dir))
        if common.wait_port(args.address, args.port, timeout=2):
            print("порт %s:%d открыт" % (args.address, args.port))
        else:
            print("порт %s:%d закрыт" % (args.address, args.port))
        return 0
    print("сервер не запущен (каталог данных %s)" % data_dir)
    return 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="Публикация файловой ИБ на автономном сервере 1С")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p):
        p.add_argument("--data-dir", default=common.DEFAULT_DATA_DIR,
                       help="каталог данных автономного сервера (по умолчанию %s)" % common.DEFAULT_DATA_DIR)
        p.add_argument("--platform-bin", default=None, help="каталог bin платформы 1С")

    p_start = sub.add_parser("start", help="запустить публикацию")
    p_start.add_argument("--db", required=True, help="путь к каталогу файловой ИБ")
    p_start.add_argument("--port", type=int, default=8314, help="HTTP-порт (по умолчанию 8314)")
    p_start.add_argument("--address", default="localhost",
                         help="сетевой интерфейс: localhost/any/IP (по умолчанию localhost)")
    p_start.add_argument("--base", default="/", help="базовый путь публикации (по умолчанию /)")
    p_start.add_argument("--service-name", default=common.DEFAULT_SERVICE_NAME,
                         help="имя HTTP-сервиса расширения (по умолчанию %s)" % common.DEFAULT_SERVICE_NAME)
    p_start.add_argument("--service-root", default=common.DEFAULT_SERVICE_ROOT,
                         help="корневой URL HTTP-сервиса (по умолчанию %s)" % common.DEFAULT_SERVICE_ROOT)
    p_start.add_argument("--user", default=None, help="пользователь ИБ (для подсказки в выводе)")
    p_start.add_argument("--password", default="", help="пароль пользователя ИБ")
    p_start.add_argument("--timeout", type=int, default=120, help="ожидание запуска, секунд")
    p_start.add_argument("--direct-regport", type=int, default=None,
                         help="порт прямого соединения ibsrv (нужен, если запущено несколько серверов)")
    p_start.add_argument("--direct-range", default=None,
                         help="диапазон портов прямого соединения ibsrv, например 1562:1593")
    add_common(p_start)

    p_stop = sub.add_parser("stop", help="остановить сервер")
    add_common(p_stop)

    p_status = sub.add_parser("status", help="статус сервера")
    p_status.add_argument("--port", type=int, default=8314, help="HTTP-порт")
    p_status.add_argument("--address", default="localhost", help="сетевой интерфейс")
    add_common(p_status)

    args = parser.parse_args(argv)
    if args.command == "start":
        return cmd_start(args)
    if args.command == "stop":
        return cmd_stop(args)
    return cmd_status(args)


if __name__ == "__main__":
    sys.exit(main())
