"""DIY Stream Deck — программа на ПК (иконка в трее).

  py  app/main.py   — с окном консоли (видно лог)
  pyw app/main.py   — без консоли, только иконка в трее

Лог пишется в app/streamdeck.log. config.json можно править на ходу —
он перечитывается сам через пару секунд после сохранения.
"""

import ctypes
import logging
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from actions import ActionRunner
from config import CONFIG_PATH, ConfigStore
from device import DeviceReader
from media import MediaController
from tray import TrayApp

LOG_PATH = Path(__file__).with_name("streamdeck.log")
CONFIG_CHECK_SECONDS = 2.0

log = logging.getLogger("main")


def setup_logging() -> None:
    handlers: list[logging.Handler] = [
        RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=1, encoding="utf-8"),
    ]
    if sys.stderr is not None:          # под pyw консоли нет
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)-7s %(name)-8s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")

    # Необработанные ошибки — в лог, а не в несуществующую консоль.
    sys.excepthook = lambda *exc: log.critical("Необработанная ошибка", exc_info=exc)
    threading.excepthook = lambda args: log.critical(
        "Необработанная ошибка в потоке %s", args.thread.name if args.thread else "?",
        exc_info=(args.exc_type, args.exc_value, args.exc_traceback))


_instance_mutex = None


def ensure_single_instance() -> bool:
    """False — программа уже запущена (второй экземпляр не сможет открыть порт)."""
    global _instance_mutex
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _instance_mutex = kernel32.CreateMutexW(None, False, "Local\\DIYStreamDeck")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def main() -> None:
    if not ensure_single_instance():
        ctypes.windll.user32.MessageBoxW(None, "DIY Stream Deck уже запущен — иконка в трее.",
                                         "DIY Stream Deck", 0x40)
        return

    setup_logging()
    log.info("Запуск")

    store = ConfigStore()
    media = MediaController()
    runner = ActionRunner(store, media)
    reader: Optional[DeviceReader] = None
    stop_watch = threading.Event()

    tray = TrayApp(
        get_port=lambda: reader.port if reader else None,
        get_config_error=lambda: store.error,
        config_path=CONFIG_PATH,
        log_path=LOG_PATH,
        on_reload=store.reload,
        on_reconnect=lambda: reader and reader.reconnect(),
    )
    store.on_change = tray.refresh

    def on_status(port: Optional[str]) -> None:
        if port is None:
            runner.release_all()
        tray.refresh()

    def watch_config() -> None:
        while not stop_watch.wait(CONFIG_CHECK_SECONDS):
            store.check_changed()

    def on_ready() -> None:
        nonlocal reader
        media.start()
        reader = DeviceReader(runner.handle, on_status)
        reader.start()
        threading.Thread(target=watch_config, name="ConfigWatch", daemon=True).start()
        log.info("Работаю. Выход — через меню иконки в трее.")

    try:
        tray.run(on_ready)          # блокирует до «Выход»
    finally:
        stop_watch.set()
        if reader:
            reader.stop()
        runner.release_all()
        media.stop()
        log.info("Выход")


if __name__ == "__main__":
    main()
