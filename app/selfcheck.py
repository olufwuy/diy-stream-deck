"""Проверка собранной программы: main.py --self-check <файл результата> (консоли в сборке нет).

Импортирует все модули (в т.ч. ленивые), ищет ресурсы, читает комплектный config.json.
Не берёт mutex, не открывает порт, не показывает окон, не пишет config.json/settings.json пользователя.
Код выхода 0 — всё в порядке, 1 — есть ошибки (список — в файле).
"""

import ctypes
import importlib
import os
import pkgutil
import sys
import tempfile
import traceback
from pathlib import Path

import paths

# Модули app/ верхнего уровня (кроме main, selfcheck и test_*): test_paths сверяет список с папкой.
MODULES = ("actions", "audio", "config", "device", "firmware", "hidmap", "i18n", "keys", "launcher", "macros",
           "media", "obs", "paths", "presets", "settings", "startup_check", "system", "webhook")
LAZY = ("winrt.windows.media.control", "winrt.windows.foundation", "PySide6.QtSvg", "serial")


def _package_modules(name: str) -> list[str]:
    package = importlib.import_module(name)
    found = [f"{name}.{m.name}" for m in pkgutil.iter_modules(package.__path__)]
    if not found:
        raise RuntimeError(f"no modules listed in {list(package.__path__)}")
    return found


def _start_qt(problems: list[str]):
    """Как в программе: QApplication без окон, затем очистка окружения (до остальных импортов)."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([sys.argv[0]])
    paths.clean_frozen_environment()
    if paths.FROZEN:
        left = [n for n in os.environ if n.startswith("_PYI_") or n in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH")]
        if left:
            problems.append(f"environment not cleaned: {left}")
        buffer = ctypes.create_unicode_buffer(1024)
        if ctypes.WinDLL("kernel32").GetDllDirectoryW(len(buffer), buffer) or buffer.value:
            problems.append(f"DLL directory is still set: {buffer.value}")
    return app


def _check_qt(problems: list[str]) -> None:
    """Qt после очистки: отрисовка SVG и запись .ico (плагин imageformats грузится лениво)."""
    from gui import icons
    pixmap = icons.logo_icon().pixmap(64, 64)
    if pixmap.isNull():
        problems.append("logo did not render")
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "test.ico"
        if not pixmap.save(str(target), "ICO") or not target.stat().st_size:
            problems.append("the .ico could not be written (imageformats plugin)")


def run(argv: list[str]) -> int:
    problems: list[str] = []

    def step(title: str, func) -> None:
        try:
            func()
        except Exception:       # любая ошибка — в отчёт, а не молчание
            problems.append(f"{title}: {traceback.format_exc().strip().splitlines()[-1]}")

    app = None

    def start() -> None:
        nonlocal app
        app = _start_qt(problems)

    step("qt start", start)     # app держим до конца: иначе Qt закроется
    names = list(MODULES) + list(LAZY)
    for package in ("gui", "lang"):
        try:
            names += [package] + _package_modules(package)
        except Exception:
            problems.append(f"{package}: {traceback.format_exc().strip().splitlines()[-1]}")
    for name in names:
        step(f"import {name}", lambda n=name: importlib.import_module(n))

    def resources() -> None:
        import gui
        import media
        import i18n
        from config import load_config
        assets = Path(gui.__file__).parent / "assets"
        missing = [str(p) for p in (assets / "check.svg", assets / "chevron.svg", paths.FIRMWARE_DIR / "streamdeck.uf2",
                                    paths.DEFAULT_CONFIG) if not p.is_file()]
        if missing:
            problems.append(f"missing files: {missing}")
        if not media.HAVE_WINRT:
            problems.append("winrt is not available")
        if not i18n.ru_dictionary():
            problems.append("no Russian translations loaded")
        if paths.DEFAULT_CONFIG.is_file():
            load_config(paths.DEFAULT_CONFIG)

    step("resources", resources)
    step("qt", lambda: _check_qt(problems))

    report = [f"frozen={paths.FROZEN} data={paths.DATA_DIR}"] + (["FAIL"] + problems if problems else ["OK"])
    if argv:
        Path(argv[0]).write_text("\n".join(report) + "\n", encoding="utf-8")
    return 1 if problems else 0
