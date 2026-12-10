"""Интеграция с Windows: запуск без окна консоли, автозапуск, ярлык на рабочем столе.

Без Qt — чтобы перезапуск без консоли можно было сделать до создания окна.
"""

import ctypes
import logging
import os
import subprocess
import sys
import winreg
from ctypes import wintypes
from pathlib import Path
from typing import Optional

import paths
from i18n import tr

log = logging.getLogger("system")

APP_DIR = Path(__file__).resolve().parent
MAIN_SCRIPT = APP_DIR / "main.py"
# Что запускают автозапуск и ярлык: в сборке PyInstaller — сам exe, без скрипта и без консоли.
ENTRY = Path(sys.executable) if paths.FROZEN else MAIN_SCRIPT
WORK_DIR = ENTRY.parent
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "DIYStreamDeck"
NO_RELAUNCH_ENV = "STREAMDECK_NO_RELAUNCH"
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008

_PYTHON_NAMES = {"python.exe", "pythonw.exe", "py.exe", "pyw.exe"}


def pythonw() -> str:
    """pythonw.exe рядом с текущим интерпретатором — запускает без консоли."""
    candidate = Path(sys.executable).with_name("pythonw.exe")
    return str(candidate if candidate.exists() else sys.executable)


def launch_command(tray: bool = False) -> str:
    start = f'"{sys.executable}"' if paths.FROZEN else f'"{pythonw()}" "{MAIN_SCRIPT}"'
    return start + (" --tray" if tray else "")


# --- запуск без консоли -------------------------------------------------------

def _process_name(pid: int) -> Optional[str]:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buffer))
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return None
        return Path(buffer.value).name.lower()
    finally:
        kernel32.CloseHandle(handle)


def console_is_ours() -> bool:
    """True — окно консоли создано только ради нас (двойной клик по main.py, ярлык на python.exe):
    к нему подключены лишь python/py. Если среди них есть cmd/powershell/терминал — запускали из
    терминала, и консоль трогать нельзя (там пользователь смотрит лог)."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel32.GetConsoleWindow():
        return False
    pids = (wintypes.DWORD * 32)()
    count = kernel32.GetConsoleProcessList(pids, len(pids))
    if not 0 < count <= len(pids):
        return False
    return all(_process_name(pid) in _PYTHON_NAMES for pid in pids[:count])


def relaunch_without_console(argv: list[str]) -> bool:
    """Если консоль только наша — перезапуститься через pythonw.exe и вернуть True (текущий процесс
    должен сразу выйти; окно консоли закроется вместе с ним). Иначе — False, работаем как есть."""
    if paths.FROZEN or os.environ.get(NO_RELAUNCH_ENV) or not console_is_ours():
        return False
    target = pythonw()
    if Path(target).name.lower() != "pythonw.exe":
        return False
    env = dict(os.environ, **{NO_RELAUNCH_ENV: "1"})   # защита от бесконечного перезапуска
    try:
        subprocess.Popen([target, str(MAIN_SCRIPT), *argv], cwd=str(APP_DIR), env=env,
                         creationflags=DETACHED_PROCESS, close_fds=True)
    except OSError:
        return False
    return True


# --- автозапуск (HKCU\...\Run) --------------------------------------------------

def autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, RUN_NAME)
    except OSError:
        return False
    return str(ENTRY).lower() in str(value).lower()


def set_autostart(enabled: bool) -> None:
    """Включить/выключить запуск вместе с Windows (сразу в трей). OSError — нет доступа к реестру."""
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, launch_command(tray=True))
        else:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except FileNotFoundError:
                pass
    log.info("Автозапуск %s", "включён" if enabled else "выключен")


# --- ярлык на рабочем столе ------------------------------------------------------

_SHORTCUT_PS = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$folder = if ($env:SD_FOLDER) { $env:SD_FOLDER } else { [Environment]::GetFolderPath('Desktop') }
$path = Join-Path $folder $env:SD_NAME
# WScript.Shell молча не сохраняет ярлык с кириллицей в имени — создаём под латинским и переименовываем.
$tmp = Join-Path $folder 'streamdeck-shortcut.tmp.lnk'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($tmp)
$s.TargetPath = $env:SD_TARGET
$s.Arguments = $env:SD_ARGS
$s.WorkingDirectory = $env:SD_DIR
if ($env:SD_ICON) { $s.IconLocation = $env:SD_ICON }
$s.Description = 'DIY Stream Deck'
$s.Save()
if (-not (Test-Path -LiteralPath $tmp)) { Write-Error 'shortcut was not saved'; exit 1 }
Move-Item -LiteralPath $tmp -Destination $path -Force
if (-not (Test-Path -LiteralPath $path)) { Write-Error 'could not rename the shortcut'; exit 1 }
Write-Output $path
"""


SHORTCUT_NAME = "DIY Stream Deck.lnk"     # постоянное: при смене языка не плодим дубли


def shortcut_name() -> str:
    """Имя ярлыка на рабочем столе (не зависит от языка интерфейса)."""
    return SHORTCUT_NAME


def create_desktop_shortcut(icon: Optional[Path] = None, folder: Optional[Path] = None) -> Path:
    """Ярлык «Стримдек» на рабочем столе (или в folder): pythonw.exe main.py — без окна консоли.
    Значения передаём через переменные окружения, чтобы не возиться с кавычками в путях."""
    env = dict(os.environ, SD_NAME=shortcut_name(), SD_TARGET=str(ENTRY) if paths.FROZEN else pythonw(),
               SD_ARGS="" if paths.FROZEN else f'"{MAIN_SCRIPT}"', SD_DIR=str(WORK_DIR),
               SD_ICON=str(icon) if icon else "", SD_FOLDER=str(folder) if folder else "")
    result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _SHORTCUT_PS],
                            env=env, capture_output=True, timeout=30, creationflags=CREATE_NO_WINDOW)
    output = result.stdout.decode("utf-8", errors="replace").strip()
    if result.returncode != 0 or not output:
        error = result.stderr.decode("utf-8", errors="replace").strip() or tr("code {code}", code=result.returncode)
        raise OSError(tr("could not create the shortcut: {error}", error=error))
    path = Path(output.splitlines()[-1])
    # Ярлык переименован из .tmp — рабочий стол об этом не узнаёт и не рисует его до обновления.
    # SHCNE_CREATE (0x2) + SHCNE_UPDATEDIR (0x1000), SHCNF_PATHW (0x5).
    try:
        ctypes.windll.shell32.SHChangeNotify(0x2, 0x5, ctypes.c_wchar_p(str(path)), None)
        ctypes.windll.shell32.SHChangeNotify(0x1000, 0x5, ctypes.c_wchar_p(str(path.parent)), None)
    except Exception as exc:
        log.warning("SHChangeNotify не сработал: %s", exc)
    log.info("Ярлык создан: %s", path)
    return path
