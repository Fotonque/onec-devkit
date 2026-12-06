#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Общие вспомогательные функции для скриптов скилла 1c-data-http."""

import glob
import os
import signal
import socket
import subprocess
import sys
import time

DEFAULT_DATA_DIR = os.environ.get(
    "ONE_C_AGENT_DATA_DIR",
    os.path.join(os.path.expanduser("~"), ".1c-agent-data"),
)
DEFAULT_EXTENSION_NAME = "АгентДанных"
DEFAULT_SERVICE_NAME = "аг_Сервис"
DEFAULT_SERVICE_ROOT = "agent"

PID_FILE = "agent-server.pid"
SERVER_EXE = "ibsrv"


def find_platform_bin(explicit=None):
    """Найти каталог bin установленной платформы 1С:Предприятие (последнюю версию)."""
    if explicit:
        if not os.path.isdir(explicit):
            raise SystemExit("каталог платформы не найден: %s" % explicit)
        return explicit
    env_bin = os.environ.get("ONE_C_PLATFORM_BIN")
    if env_bin:
        if not os.path.isdir(env_bin):
            raise SystemExit("ONE_C_PLATFORM_BIN указывает на несуществующий каталог: %s" % env_bin)
        return env_bin
    patterns = [
        r"C:\Program Files\1cv8\*\bin",
        r"C:\Program Files (x86)\1cv8\*\bin",
        "/opt/1cv8/x86_64/*",
        "/opt/1cv8/i386/*",
        "/opt/1cv8/*",
        "/opt/1C/v8.3/*",
    ]
    dirs = []
    for pattern in patterns:
        dirs.extend(d for d in glob.glob(pattern) if os.path.isdir(d))

    def version_key(path):
        parts = path.replace("\\", "/").split("/")
        nums = []
        for part in parts:
            if part and part[0].isdigit():
                nums.extend(int(x) for x in part.split(".") if x.isdigit())
        return nums

    dirs.sort(key=version_key)
    if not dirs:
        raise SystemExit("не найдена установленная платформа 1С (укажите --platform-bin)")
    return dirs[-1]


def find_exe(platform_bin, name):
    for candidate in (name + ".exe", name):
        path = os.path.join(platform_bin, candidate)
        if os.path.isfile(path):
            return path
    raise SystemExit("не найден %s в %s" % (name, platform_bin))


def find_ibcmd(platform_bin=None):
    return find_exe(find_platform_bin(platform_bin), "ibcmd")


def find_ibsrv(platform_bin=None):
    return find_exe(find_platform_bin(platform_bin), "ibsrv")


def is_alive(pid):
    """Проверить, существует ли процесс с таким PID (безопасно для Windows)."""
    if not pid:
        return False
    if os.name == "nt":
        import ctypes
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if handle:
            kernel32.CloseHandle(handle)
            return True
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def read_pid_file(data_dir):
    path = os.path.join(data_dir, PID_FILE)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="ascii", errors="ignore") as f:
            text = f.read().strip()
        return int(text) if text else None
    except (ValueError, OSError):
        return None


def write_pid_file(data_dir, pid):
    with open(os.path.join(data_dir, PID_FILE), "w", encoding="ascii") as f:
        f.write(str(int(pid)))


def remove_pid_file(data_dir):
    try:
        os.remove(os.path.join(data_dir, PID_FILE))
    except OSError:
        pass


def _read_lock_pid(data_dir):
    path = os.path.join(data_dir, "lock.pid")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="ascii", errors="ignore") as f:
            text = f.read().strip()
        return int(text) if text else None
    except (ValueError, OSError):
        return None


def find_server_pids(data_dir):
    """Найти процессы ibsrv, запущенные с --data=<data_dir> (кросс-платформенно)."""
    data_dir = os.path.abspath(data_dir)
    pids = []
    try:
        if os.name == "nt":
            cmd = ("Get-CimInstance Win32_Process -Filter \"Name='%s.exe'\" | "
                   "Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress" % SERVER_EXE)
            out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 timeout=60).stdout.decode("utf-8", "replace").strip()
            import json
            if out:
                items = json.loads(out)
                if isinstance(items, dict):
                    items = [items]
                for item in items:
                    line = (item.get("CommandLine") or "").lower()
                    if data_dir.lower() in line:
                        pids.append(int(item["ProcessId"]))
        else:
            out = subprocess.run(["pgrep", "-af", SERVER_EXE],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 timeout=60).stdout.decode("utf-8", "replace")
            for line in out.splitlines():
                parts = line.split(None, 1)
                if len(parts) == 2 and data_dir in parts[1]:
                    pids.append(int(parts[0]))
    except Exception:
        pass
    return pids


def server_running(data_dir):
    """Вернуть PID запущенного сервера для каталога данных или None."""
    pid = read_pid_file(data_dir)
    if pid and is_alive(pid):
        return pid
    pid = _read_lock_pid(data_dir)
    if pid and is_alive(pid):
        return pid
    found = find_server_pids(data_dir)
    return found[0] if found else None


def stop_server(data_dir, timeout=25.0, quiet=False):
    """Остановить автономный сервер, запущенный для каталога данных data_dir."""
    data_dir = os.path.abspath(data_dir)
    pids = find_server_pids(data_dir)
    pid = read_pid_file(data_dir)
    if pid and is_alive(pid) and pid not in pids:
        pids.append(pid)
    if not pids:
        if not quiet:
            print("сервер не запущен")
        remove_pid_file(data_dir)
        return True
    if not quiet:
        print("останавливаю ibsrv pid=%s" % ", ".join(str(p) for p in pids))
    for one in pids:
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(one), "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                os.kill(one, signal.SIGTERM)
        except OSError:
            pass
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not any(is_alive(p) for p in pids):
            remove_pid_file(data_dir)
            if not quiet:
                print("сервер остановлен")
            return True
        time.sleep(0.5)
    if not quiet:
        print("не удалось остановить сервер за %.0f c" % timeout)
    return False


def wait_port(host, port, timeout=120.0):
    """Дождаться, когда TCP-порт начнёт принимать подключения."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def run_checked(cmd, description=None, timeout=1800):
    """Запустить команду, напечатать её вывод, вернуть код возврата."""
    if description:
        print("== %s" % description)
    print("+ " + " ".join(cmd))
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    except subprocess.TimeoutExpired:
        print("таймаут выполнения команды (%.0f c)" % timeout)
        return 1
    out = proc.stdout.decode("utf-8", "replace")
    if out:
        print(out.rstrip())
    return proc.returncode


def run_ibcmd_stdin(ibcmd, args, user=None, password=None, timeout=600):
    """Запустить ibcmd с передачей имени/пароля пользователя ИБ через stdin.

    Некоторые режимы ibcmd (extension ...) не принимают --user/--password и
    запрашивают их интерактивно.
    """
    cmd = [ibcmd] + list(args)
    print("+ " + " ".join(cmd))
    if not user:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = proc.stdout.decode("utf-8", "replace")
        if out:
            print(out.rstrip())
        return proc.returncode
    encoding = "cp866" if os.name == "nt" else "utf-8"
    payload = (user + "\r\n" + (password or "") + "\r\n").encode(encoding)
    try:
        proc = subprocess.run(cmd, input=payload, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=timeout)
    except subprocess.TimeoutExpired:
        print("таймаут выполнения ibcmd")
        return 1
    out = proc.stdout.decode("utf-8", "replace")
    if out:
        print(out.rstrip())
    return proc.returncode
