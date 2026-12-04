"""Прошивка Pico из программы: firmware/streamdeck собирается и загружается через arduino-cli.

Инструменты ставит setup.bat в TOOLS_DIR (свой arduino-cli + ядро arduino-pico); запасной вариант —
arduino-cli из PATH или из Arduino IDE 2 (ядро тогда должно быть установлено в самой IDE).
Сборка идёт, пока кнопки ещё работают; порт освобождается только на время загрузки.
Плата в режиме BOOTSEL (без COM-порта) тоже прошивается.
"""

import logging
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Callable

from device import DeviceReader

log = logging.getLogger("firmware")

SKETCH = Path(__file__).resolve().parent.parent / "firmware" / "streamdeck"
FQBN = "rp2040:rp2040:rpipico:usbstack=tinyusb"      # те же настройки платы, что в Arduino IDE
BUILD_DIR = Path(tempfile.gettempdir()) / "streamdeck-firmware"   # остаётся — повторная сборка быстрее
# Свои инструменты прошивки (ставит setup.ps1, тот же путь там), вне папки проекта — тулчейн большой.
TOOLS_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "DIYStreamDeck" / "arduino"
BOOTSEL_PORT = "UF2_Board"      # так arduino-pico называет плату в режиме BOOTSEL
COMPILE_TIMEOUT = 600           # первая сборка бывает долгой
UPLOAD_TIMEOUT = 120
ERROR_LINES = 6


class FlashError(Exception):
    pass


def find_cli() -> list[str]:
    """Команда запуска arduino-cli: свой из TOOLS_DIR, затем PATH, затем Arduino IDE 2."""
    own = TOOLS_DIR / "arduino-cli.exe"
    own_config = TOOLS_DIR / "arduino-cli.yaml"
    if own.is_file() and (TOOLS_DIR / "data" / "packages" / "rp2040").is_dir():   # ядро доустановлено
        return [str(own), "--config-file", str(own_config)] if own_config.is_file() else [str(own)]
    tail = Path("Arduino IDE", "resources", "app", "lib", "backend", "resources", "arduino-cli.exe")
    roots = (os.environ.get("LOCALAPPDATA", "") + r"\Programs", os.environ.get("ProgramFiles", ""))
    found = shutil.which("arduino-cli") or next((str(Path(r) / tail) for r in roots if (Path(r) / tail).is_file()), None)
    if not found:
        raise FlashError("нет инструментов прошивки — запустите setup.bat (или установите Arduino IDE 2)")
    config = Path.home() / ".arduinoIDE" / "arduino-cli.yaml"
    return [found, "--config-file", str(config)] if config.is_file() else [found]


def _run(command: list, timeout: int) -> None:
    try:
        result = subprocess.run([str(part) for part in command], capture_output=True, timeout=timeout,
                                encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise FlashError(f"arduino-cli не закончил за {timeout} с") from None
    except OSError as exc:
        raise FlashError(f"не удалось запустить arduino-cli: {exc}") from None
    if result.returncode:
        output = f"{result.stdout}\n{result.stderr}".strip()
        log.error("arduino-cli:\n%s", output)
        lines = [line for line in output.splitlines() if line.strip()]
        raise FlashError("\n".join(lines[-ERROR_LINES:]) or f"arduino-cli: код {result.returncode}")


def flash(device: DeviceReader, progress: Callable[[str], None]) -> None:
    """Собрать и загрузить прошивку. FlashError — что пошло не так."""
    cli = find_cli()
    progress("Собираю прошивку… первый раз это может занять несколько минут")
    _run([*cli, "compile", "--fqbn", FQBN, "--build-path", BUILD_DIR, SKETCH], COMPILE_TIMEOUT)
    progress("Загружаю в контроллер — не отключайте его…")
    with device.suspended():
        port = device.target_port() or BOOTSEL_PORT
        log.info("Прошиваю %s", port)
        upload = [*cli, "upload", "--fqbn", FQBN, "--input-dir", BUILD_DIR, "--port"]
        try:
            _run([*upload, port, SKETCH], UPLOAD_TIMEOUT)
        except FlashError as exc:
            # uf2conv ждёт диск RPI-RP2 после сброса только 10 с, а Windows (и ВМ) монтирует его дольше
            if port == BOOTSEL_PORT or "No drive to deploy" not in str(exc):
                raise
            log.info("Диск RPI-RP2 не успел появиться, жду ещё раз")
            _run([*upload, BOOTSEL_PORT, SKETCH], UPLOAD_TIMEOUT)


def start(device: DeviceReader, progress: Callable[[str], None], done: Callable[[bool, str], None]) -> None:
    """flash() в отдельном потоке; progress и done вызываются из него."""
    def job() -> None:
        try:
            flash(device, progress)
        except FlashError as exc:
            log.error("Прошивка не загружена: %s", exc)
            done(False, str(exc))
        except Exception as exc:
            log.exception("Прошивка: ошибка")
            done(False, f"{type(exc).__name__}: {exc}")
        else:
            log.info("Прошивка загружена")
            done(True, "Прошивка загружена, контроллер переподключится сам")

    threading.Thread(target=job, name="Firmware", daemon=True).start()
