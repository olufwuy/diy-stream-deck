"""Где что лежит: из исходников (всё рядом с app/) и в сборке PyInstaller (данные пользователя — в %LOCALAPPDATA%).

Только стандартная библиотека. Читаемые ресурсы (gui/assets, lang) в сборке лежат по тем же
относительным путям, так что Path(__file__) для них работает; здесь — то, что пишется, и прошивка.
"""

import ctypes
import logging
import os
import shutil
import sys
from pathlib import Path

log = logging.getLogger("paths")

FROZEN = bool(getattr(sys, "frozen", False))
APP_DIR = Path(__file__).resolve().parent

if FROZEN:
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
    DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "DIYStreamDeck"
    FIRMWARE_DIR = BUNDLE_DIR / "firmware"
    DEFAULT_CONFIG = BUNDLE_DIR / "release" / "config.json"
else:
    BUNDLE_DIR = APP_DIR
    DATA_DIR = APP_DIR
    FIRMWARE_DIR = APP_DIR.parent / "firmware"
    DEFAULT_CONFIG = APP_DIR.parent / "release" / "config.json"

CONFIG_PATH = DATA_DIR / "config.json"
SETTINGS_PATH = DATA_DIR / "settings.json"
LOG_PATH = DATA_DIR / "streamdeck.log"
BACKUP_DIR = DATA_DIR / "backups"


def prepare_data_dir() -> None:
    """Первый запуск (сборка или свежий git clone): создать DATA_DIR и положить комплектный config.json.
    Существующий config.json (даже сломанный) не трогаем. OSError — наверх, окном запуска."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG_PATH.exists() and (FROZEN or DEFAULT_CONFIG.exists()):    # в dist/DIYStreamDeck папки release нет
        tmp = CONFIG_PATH.with_name(CONFIG_PATH.name + ".tmp")      # атомарно: недокопированный config.json не появится
        shutil.copyfile(DEFAULT_CONFIG, tmp)
        os.replace(tmp, CONFIG_PATH)
        log.info("Первый запуск: скопирован %s", DEFAULT_CONFIG)


def clean_frozen_environment() -> None:
    """Сборка PyInstaller оставляет в окружении процесса пути к своей папке (PATH, QT_PLUGIN_PATH, _PYI_*);
    их унаследуют запускаемые программы (чужое Qt-приложение подхватило бы наши DLL и плагины).
    SetDllDirectory загрузчика тоже наследуется дочерними процессами (проверено опытом) — сбрасываем.
    Вызывать после создания QApplication: Qt уже запомнил пути плагинов."""
    if not FROZEN:
        return
    ctypes.WinDLL("kernel32").SetDllDirectoryW(None)
    for name in [n for n in os.environ if n.startswith("_PYI_")]:
        del os.environ[name]
    for name in ("PYINSTALLER_RESET_ENVIRONMENT", "QT_PLUGIN_PATH", "QML2_IMPORT_PATH"):
        os.environ.pop(name, None)
    mine = os.path.normcase(str(BUNDLE_DIR))
    parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if os.path.normcase(p) != mine]
    os.environ["PATH"] = os.pathsep.join(parts)
