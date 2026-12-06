#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Установка/удаление расширения «АгентДанных» в файловую ИБ через ibcmd.

Подготовка базы к работе через HTTP (без COM):
  1) останавливает автономный сервер (если запущен для этого каталога данных);
  2) загружает расширение из XML в базу: ibcmd config import;
  3) проверяет метаданные и модули: ibcmd config check;
  4) применяет расширение к конфигурации БД: ibcmd config apply.

Примеры:
    python deploy.py --db "<каталог файловой ИБ>" --user "<пользователь>"
    python deploy.py --db "<каталог файловой ИБ>" --user "<пользователь>" --remove

Требования: установленная платформа 1С 8.3.27+ (ibcmd), монопольный доступ к базе
на время установки (автономный сервер и клиентские сеансы базы должны быть закрыты).
"""

import argparse
import os
import sys

import common


def main(argv=None):
    parser = argparse.ArgumentParser(description="Установка расширения АгентДанных в файловую ИБ")
    parser.add_argument("--db", required=True, help="путь к каталогу файловой информационной базы")
    parser.add_argument("--user", default=None, help="пользователь ИБ (если в базе заданы пользователи)")
    parser.add_argument("--password", default=None, help="пароль пользователя ИБ")
    parser.add_argument("--platform-bin", default=None, help="каталог bin платформы 1С")
    parser.add_argument("--extension-dir", default=None,
                        help="каталог с XML расширения (по умолчанию ../extension рядом со скриптом)")
    parser.add_argument("--extension-name", default=common.DEFAULT_EXTENSION_NAME,
                        help="имя расширения (по умолчанию %s)" % common.DEFAULT_EXTENSION_NAME)
    parser.add_argument("--data-dir", default=common.DEFAULT_DATA_DIR,
                        help="каталог данных автономного сервера, который нужно остановить")
    parser.add_argument("--no-stop", action="store_true", help="не останавливать автономный сервер")
    parser.add_argument("--remove", action="store_true", help="удалить расширение из базы")
    args = parser.parse_args(argv)

    db = os.path.abspath(args.db)
    if not os.path.isdir(db):
        raise SystemExit("каталог базы не найден: %s" % db)

    if args.extension_dir:
        extension_dir = os.path.abspath(args.extension_dir)
    else:
        extension_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                     "extension")
    if not args.remove and not os.path.isdir(extension_dir):
        raise SystemExit("каталог расширения не найден: %s" % extension_dir)

    ibcmd = common.find_ibcmd(args.platform_bin)
    print("ibcmd: %s" % ibcmd)

    if not args.no_stop:
        common.stop_server(args.data_dir)

    base_args = ["--database-path=" + db]
    if args.user:
        base_args.append("--user=" + args.user)
    if args.password is not None:
        base_args.append("--password=" + args.password)

    if args.remove:
        print("== удаление расширения")
        code = common.run_ibcmd_stdin(
            ibcmd,
            ["extension", "delete", "--name=" + args.extension_name, "--database-path=" + db],
            user=args.user, password=args.password)
        if code != 0:
            print("не удалось удалить расширение (код %d)" % code)
            return code
        code = common.run_checked(
            [ibcmd, "config", "apply", "--force"] + base_args,
            "обновление конфигурации БД после удаления")
        if code != 0:
            return code
        print("расширение %s удалено" % args.extension_name)
        return 0

    code = common.run_checked(
        [ibcmd, "config", "import", extension_dir, "--extension=" + args.extension_name] + base_args,
        "импорт расширения из XML")
    if code != 0:
        print("импорт не удался (код %d)" % code)
        return code

    code = common.run_checked(
        [ibcmd, "config", "check", "--extension=" + args.extension_name, "--force"] + base_args,
        "проверка расширения")
    if code != 0:
        print("проверка не удалась (код %d)" % code)
        return code

    code = common.run_checked(
        [ibcmd, "config", "apply", "--extension=" + args.extension_name, "--force"] + base_args,
        "применение расширения к конфигурации БД")
    if code != 0:
        print("применение не удалось (код %d)" % code)
        return code

    print("готово: расширение %s установлено в %s" % (args.extension_name, db))
    print("запустите публикацию: python publish.py start --db \"%s\"" % db)
    return 0


if __name__ == "__main__":
    sys.exit(main())
