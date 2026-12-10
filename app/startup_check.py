"""Проверка окружения до запуска программы и понятные окна с ошибками.

Только стандартная библиотека: модуль должен работать, даже когда PySide6 и остальное не установлены.
Программа запускается через pythonw, трассировку никто не видит, поэтому ошибки показываем окном.
"""

from __future__ import annotations

import ctypes
import importlib
import logging
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import i18n
from i18n import tr
from paths import FROZEN, LOG_PATH, SETTINGS_PATH

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
TITLE = "DIY Stream Deck"
MIN_PYTHON = (3, 10)

MB_ICONERROR = 0x10
MB_SETFOREGROUND = 0x10000
MB_TOPMOST = 0x40000


def _required() -> tuple:
    """(модуль для пробного импорта, название для человека)."""
    return (
        ("PySide6.QtWidgets", tr("PySide6 - the program window")),
        ("serial", tr("pyserial - connection to the board")),
    )


log = logging.getLogger("startup")


def _can_import(name: str) -> bool:
    try:
        importlib.import_module(name)
        return True
    except Exception:       # нет пакета или сломана установка (например, нет DLL)
        return False


def check(version_info=None) -> list[str]:
    """Список проблем (по-человечески). Пустой — всё в порядке."""
    problems = []
    version = tuple(version_info if version_info is not None else sys.version_info[:3])
    if version[:2] < MIN_PYTHON:
        problems.append(tr("Python {required} or newer (you have {current})",
                           required=f"{MIN_PYTHON[0]}.{MIN_PYTHON[1]}", current=".".join(map(str, version))))
    for module, title in _required():
        if not _can_import(module):
            problems.append(title)
    return problems


def message(problems: list[str], root: Optional[Path] = None, prefix: Optional[str] = None) -> str:
    root = ROOT if root is None else Path(root)
    prefix = sys.prefix if prefix is None else prefix
    lines = [tr("The program cannot start. Missing:"), ""]
    lines += [f"  • {p}" for p in problems]
    lines += ["", tr("Reinstall the program.") if FROZEN
              else tr("Run setup.bat in the program folder, it will install everything.")]
    venv = root / ".venv"
    try:
        foreign = venv.is_dir() and Path(prefix).resolve() != venv.resolve()
    except OSError:
        foreign = False
    if foreign:
        lines += ["", tr("The program seems to be running with the wrong Python. Start it with the "
                         "DIY Stream Deck shortcut or through setup.bat.")]
    return "\n".join(lines)


def show_error(title: str, text: str) -> None:
    """Окно с ошибкой (работает и под pythonw) + запись в лог, если он уже настроен."""
    if logging.getLogger().handlers:
        log.error("%s: %s", title, text.replace("\n", " "))
    try:
        user32 = ctypes.windll.user32
        user32.MessageBoxW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
        user32.MessageBoxW.restype = ctypes.c_int
        user32.MessageBoxW(None, text, title, MB_ICONERROR | MB_SETFOREGROUND | MB_TOPMOST)
    except Exception:
        pass


def _append_log(text: str) -> None:
    """Лог ещё не настроен — дописать строку в файл напрямую."""
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} ERROR   startup  {text.replace(chr(10), ' ')}\n")
    except OSError:
        pass


def apply_language(path: Optional[Path] = None) -> None:
    """Язык интерфейса из settings.json — до любых окон. Не читается — английский."""
    code = None
    try:
        import json
        data = json.loads((SETTINGS_PATH if path is None else Path(path)).read_text(encoding="utf-8-sig"))
        code = data.get("language") if isinstance(data, dict) else None
    except (OSError, ValueError):
        pass
    i18n.set_language(code)


def ensure_or_exit() -> None:
    apply_language()
    problems = check()
    if not problems:
        return
    text = message(problems)
    if not logging.getLogger().handlers:
        _append_log(text)
    show_error(TITLE, text)
    sys.exit(1)


class RateLimiter:
    """allow() — True не чаще раза в interval секунд."""

    def __init__(self, interval: float, clock: Callable[[], float] = time.monotonic):
        self.interval = interval
        self._clock = clock
        self._last: Optional[float] = None
        self._lock = threading.Lock()

    def allow(self) -> bool:
        with self._lock:
            now = self._clock()
            if self._last is not None and now - self._last < self.interval:
                return False
            self._last = now
            return True
