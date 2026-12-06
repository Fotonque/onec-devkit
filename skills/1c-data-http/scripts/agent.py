#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Клиент HTTP-сервиса «Агент данных» 1С:Предприятия (расширение АгентДанных).

Кроссплатформенный: только стандартная библиотека Python 3 (urllib).
Работает с любой базой, опубликованной автономным сервером (ibsrv) с
расширением «АгентДанных» и HTTP-сервисом с корневым URL /hs/agent.

Примеры:
    python agent.py ping
    python agent.py info
    python agent.py info --objects "Справочник.Номенклатура,Документ.ПриходнаяНакладная"
    python agent.py query --query "ВЫБРАТЬ ПЕРВЫЕ 10 Наименование, Ссылка ИЗ Справочник.Номенклатура" --top 10
    python agent.py write --json-file write.json
    python agent.py delete --object Справочник.Номенклатура --uuid 00000000-...
    python agent.py odata --all
    python agent.py eval --expr "2+2"

Ответ — JSON в stdout; код возврата 0 при "ok": true, иначе 1.
"""

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_URL = os.environ.get("ONE_C_AGENT_URL", "http://127.0.0.1:8314")
DEFAULT_USER = os.environ.get("ONE_C_AGENT_USER") or None
DEFAULT_PASSWORD = os.environ.get("ONE_C_AGENT_PASSWORD", "")


def _auth_header(user, password):
    if not user:
        return {}
    token = base64.b64encode((user + ":" + password).encode("utf-8")).decode("ascii")
    return {"Authorization": "Basic " + token}


def _http(method, url, user=None, password="", payload=None, headers=None, timeout=180):
    """Выполнить HTTP-запрос и вернуть (status, parsed_json_or_text)."""
    data = None
    hdrs = {"Accept": "application/json, text/plain, */*"}
    if headers:
        hdrs.update(headers)
    if payload is not None:
        if isinstance(payload, (bytes, bytearray)):
            data = bytes(payload)
        else:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json; charset=utf-8")
    hdrs.update(_auth_header(user, password))
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            try:
                return resp.status, json.loads(body)
            except ValueError:
                return resp.status, body
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body)
        except ValueError:
            parsed = {"ok": False, "error": body, "http_status": err.code}
        if isinstance(parsed, dict):
            parsed.setdefault("http_status", err.code)
        return err.code, parsed
    except urllib.error.URLError as err:
        return 0, {"ok": False, "error": "нет связи с публикацией: %s" % err}


def _service_call(method, payload=None, url=DEFAULT_URL, user=None, password="", timeout=180):
    """Вызвать метод HTTP-сервиса /hs/agent/<method>."""
    http_method = "GET" if method == "ping" else "POST"
    full = url.rstrip("/") + "/hs/agent/" + method
    return _http(http_method, full, user=user, password=password, payload=payload, timeout=timeout)


# --- публичное API для импорта из других скриптов ---------------------------

def ping(url=DEFAULT_URL, user=None, password=""):
    return _service_call("ping", None, url, user, password)


def info(url=DEFAULT_URL, user=None, password="", objects=None):
    payload = {}
    if objects:
        if isinstance(objects, str):
            objects = [x.strip() for x in objects.split(",") if x.strip()]
        payload["objects"] = list(objects)
    return _service_call("info", payload, url, user, password)


def query(url=DEFAULT_URL, user=None, password="", query_text="", top=100):
    return _service_call("query", {"query": query_text, "top": top}, url, user, password)


def write(url=DEFAULT_URL, user=None, password="", data=None):
    return _service_call("write", data, url, user, password)


def delete(url=DEFAULT_URL, user=None, password="", object_name="", uuid=""):
    return _service_call("delete", {"object": object_name, "uuid": uuid}, url, user, password)


def set_odata(url=DEFAULT_URL, user=None, password="", all_objects=False, include=None):
    payload = {}
    if all_objects:
        payload["all"] = True
    elif include is not None:
        payload["include"] = list(include)
    return _service_call("odata", payload, url, user, password)


def evaluate(url=DEFAULT_URL, user=None, password="", expr=""):
    return _service_call("eval", {"expr": expr}, url, user, password)


# --- OData (стандартный интерфейс) -----------------------------------------

def odata_read(url=DEFAULT_URL, user=None, password="", entity="", top=10,
               select=None, filter_expr=None, orderby=None, fmt="json"):
    params = []
    if fmt:
        params.append(("$format", fmt))
    if top:
        params.append(("$top", str(top)))
    if select:
        params.append(("$select", select))
    if filter_expr:
        params.append(("$filter", filter_expr))
    if orderby:
        params.append(("$orderby", orderby))
    full = url.rstrip("/") + "/odata/standard.odata/" + urllib.parse.quote(entity)
    if params:
        full += "?" + urllib.parse.urlencode(params)
    return _http("GET", full, user=user, password=password)


def odata_write(url=DEFAULT_URL, user=None, password="", method="POST", entity="",
                body=None, user_name=None, user_password=None):
    full = url.rstrip("/") + "/odata/standard.odata/" + urllib.parse.quote(entity)
    payload = body
    headers = {"Content-Type": "application/json; charset=utf-8"}
    return _http(method, full, user=user_name, password=user_password or "",
                 payload=payload, headers=headers)


# --- CLI --------------------------------------------------------------------

def _print_result(status, result, quiet=False):
    if isinstance(result, (dict, list)):
        text = json.dumps(result, ensure_ascii=False, indent=2)
    else:
        text = str(result)
    if not quiet:
        print(text)
    ok = True
    if isinstance(result, dict):
        ok = bool(result.get("ok", True))
    return 0 if ok else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="Клиент HTTP-сервиса 1С «Агент данных»")
    parser.add_argument("command",
                        choices=["ping", "info", "query", "write", "delete", "odata", "eval",
                                 "odata-read", "odata-write", "raw"],
                        help="действие")
    parser.add_argument("--url", default=DEFAULT_URL,
                        help="корень публикации, по умолчанию %s" % DEFAULT_URL)
    parser.add_argument("--user", default=DEFAULT_USER, help="пользователь базы (Basic auth)")
    parser.add_argument("--password", default=DEFAULT_PASSWORD, help="пароль пользователя")
    parser.add_argument("--objects", help="info: список объектов через запятую")
    parser.add_argument("--query", help="query: текст запроса 1С")
    parser.add_argument("--query-file", help="query: файл с текстом запроса 1С")
    parser.add_argument("--top", type=int, default=10, help="query/odata: предел строк")
    parser.add_argument("--json-file", help="write: файл JSON с описанием объекта")
    parser.add_argument("--json", help="write: JSON с описанием объекта (строкой)")
    parser.add_argument("--object", help="delete: полное имя объекта, например Справочник.Номенклатура")
    parser.add_argument("--uuid", help="delete: УИД объекта")
    parser.add_argument("--all", action="store_true", help="odata: включить весь состав OData")
    parser.add_argument("--include", help="odata: список объектов через запятую")
    parser.add_argument("--empty", action="store_true", help="odata: очистить состав OData")
    parser.add_argument("--expr", help="eval: выражение встроенного языка")
    parser.add_argument("--entity", help="odata-read/odata-write: набор OData, например Catalog_Номенклатура")
    parser.add_argument("--select", help="odata-read: $select")
    parser.add_argument("--filter", help="odata-read: $filter")
    parser.add_argument("--orderby", help="odata-read: $orderby")
    parser.add_argument("--method", default="POST", help="odata-write: HTTP-метод (POST/PUT/DELETE)")
    parser.add_argument("--body-file", help="odata-write: файл JSON тела")
    parser.add_argument("--body", help="odata-write: JSON тела строкой")
    parser.add_argument("--quiet", action="store_true", help="не печатать ответ")
    args = parser.parse_args(argv)

    status = 0
    if args.command == "ping":
        status, res = ping(args.url, args.user, args.password)
    elif args.command == "info":
        status, res = info(args.url, args.user, args.password, objects=args.objects)
    elif args.command == "query":
        text = args.query
        if args.query_file:
            with open(args.query_file, "r", encoding="utf-8-sig") as f:
                raw = f.read()
            try:
                parsed = json.loads(raw)
            except ValueError:
                parsed = None
            if isinstance(parsed, dict) and "query" in parsed:
                text = parsed["query"]
                if parsed.get("top") and args.top == 10:
                    args.top = int(parsed["top"])
            else:
                text = raw
        if not text:
            print("нужен --query или --query-file", file=sys.stderr)
            return 2
        status, res = query(args.url, args.user, args.password, query_text=text, top=args.top)
    elif args.command == "write":
        if args.json_file:
            with open(args.json_file, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
        elif args.json:
            data = json.loads(args.json)
        else:
            print("нужен --json-file или --json", file=sys.stderr)
            return 2
        status, res = write(args.url, args.user, args.password, data=data)
    elif args.command == "delete":
        status, res = delete(args.url, args.user, args.password,
                             object_name=args.object or "", uuid=args.uuid or "")
    elif args.command == "odata":
        include = None
        if args.empty:
            include = []
        elif args.include is not None:
            include = [x.strip() for x in args.include.split(",") if x.strip()]
        status, res = set_odata(args.url, args.user, args.password,
                                all_objects=args.all, include=include)
    elif args.command == "eval":
        status, res = evaluate(args.url, args.user, args.password, expr=args.expr or "")
    elif args.command == "odata-read":
        if not args.entity:
            print("нужен --entity", file=sys.stderr)
            return 2
        status, res = odata_read(args.url, args.user, args.password, entity=args.entity,
                                 top=args.top, select=args.select, filter_expr=args.filter,
                                 orderby=args.orderby)
    elif args.command == "odata-write":
        if not args.entity:
            print("нужен --entity", file=sys.stderr)
            return 2
        body = None
        if args.body_file:
            with open(args.body_file, "r", encoding="utf-8-sig") as f:
                body = json.load(f)
        elif args.body:
            body = json.loads(args.body)
        status, res = _http(args.method,
                            args.url.rstrip("/") + "/odata/standard.odata/" + urllib.parse.quote(args.entity),
                            user=args.user, password=args.password, payload=body)
    else:  # raw
        if not args.method:
            print("raw: укажите --method (ping/info/query/...)", file=sys.stderr)
            return 2
        payload = None
        if args.json_file:
            with open(args.json_file, "r", encoding="utf-8-sig") as f:
                payload = json.load(f)
        elif args.json:
            payload = json.loads(args.json)
        status, res = _service_call(args.method, payload, args.url, args.user, args.password)

    code = _print_result(status, res, quiet=args.quiet)
    return code


if __name__ == "__main__":
    sys.exit(main())
