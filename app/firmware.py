"""Прошивка Pico из программы: firmware/streamdeck собирается и загружается через arduino-cli.

Инструменты ставит setup.bat в TOOLS_DIR (свой arduino-cli + ядро arduino-pico); запасной вариант —
arduino-cli из PATH или из Arduino IDE 2 (ядро тогда должно быть установлено в самой IDE).
Сборка идёт, пока кнопки ещё работают; порт освобождается только на время загрузки.
Плата в режиме BOOTSEL (без COM-порта) тоже прошивается.
Нет arduino-cli, но есть готовый firmware/streamdeck.uf2 — копируем его на диск RPI-RP2.
Пересобрать .uf2 после правок скетча: py app/firmware.py --build-uf2
"""

import ctypes
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import serial

from device import DeviceReader
from i18n import tr
from paths import FIRMWARE_DIR, FROZEN

log = logging.getLogger("firmware")

SKETCH = FIRMWARE_DIR / "streamdeck"
FQBN = "rp2040:rp2040:rpipico:usbstack=tinyusb"      # те же настройки платы, что в Arduino IDE
BUILD_DIR = Path(tempfile.gettempdir()) / "streamdeck-firmware"   # остаётся — повторная сборка быстрее
# Свои инструменты прошивки (ставит setup.ps1, тот же путь там), вне папки проекта — тулчейн большой.
TOOLS_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "DIYStreamDeck" / "arduino"
BOOTSEL_PORT = "UF2_Board"      # так arduino-pico называет плату в режиме BOOTSEL
UF2_FILE = SKETCH.parent / "streamdeck.uf2"      # готовая прошивка на случай, когда arduino-cli нет
UF2_LABEL = "RPI-RP2"
DRIVE_WAIT = 30                 # сколько ждём появления диска после сброса / зажатия BOOTSEL, с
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
        raise FlashError(tr("no flashing tools - install Arduino IDE 2") if FROZEN
                         else tr("no flashing tools - run setup.bat (or install Arduino IDE 2)"))
    config = Path.home() / ".arduinoIDE" / "arduino-cli.yaml"
    return [found, "--config-file", str(config)] if config.is_file() else [found]


def _run(command: list, timeout: int) -> None:
    try:
        result = subprocess.run([str(part) for part in command], capture_output=True, timeout=timeout,
                                encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise FlashError(tr("arduino-cli did not finish within {seconds} s", seconds=timeout)) from None
    except OSError as exc:
        raise FlashError(tr("could not start arduino-cli: {error}", error=exc)) from None
    if result.returncode:
        output = f"{result.stdout}\n{result.stderr}".strip()
        log.error("arduino-cli:\n%s", output)
        lines = [line for line in output.splitlines() if line.strip()]
        raise FlashError("\n".join(lines[-ERROR_LINES:]) or tr("arduino-cli: exit code {code}", code=result.returncode))


DRIVE_REMOVABLE = 2
SEM_FAILCRITICALERRORS, SEM_NOOPENFILEERRORBOX = 0x1, 0x8000
BOOTLOADER_MARKS = ("RP2040", "RPI-RP2")        # что должно быть в INFO_UF2.TXT нашей платы
PORT_WAIT = 15                  # сколько ждём COM-порт платы после записи, с
VANISH_POLLS = 6                # после ошибки копирования опрашиваем диск столько раз по 0,5 с


def list_volumes() -> list[tuple[str, str]]:
    """Съёмные тома Windows: [(корень, метка)]. Без окон «вставьте диск» для пустых дисководов."""
    kernel32 = ctypes.windll.kernel32
    kernel32.GetLogicalDrives.restype = ctypes.c_uint32
    kernel32.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
    kernel32.GetDriveTypeW.restype = ctypes.c_uint
    kernel32.GetVolumeInformationW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32,
                                               ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                               ctypes.c_wchar_p, ctypes.c_uint32]
    kernel32.GetVolumeInformationW.restype = ctypes.c_int
    kernel32.SetErrorMode.argtypes = [ctypes.c_uint]
    kernel32.SetErrorMode.restype = ctypes.c_uint
    volumes = []
    old_mode = kernel32.SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX)
    try:
        mask = kernel32.GetLogicalDrives()
        for index in range(26):
            if not mask >> index & 1:
                continue
            root = f"{chr(65 + index)}:\\"
            if kernel32.GetDriveTypeW(root) != DRIVE_REMOVABLE:
                continue
            label = ctypes.create_unicode_buffer(261)
            if kernel32.GetVolumeInformationW(root, label, 261, None, None, None, None, 0):
                volumes.append((root, label.value))
    finally:
        kernel32.SetErrorMode(old_mode)
    return volumes


def _is_pico_info(root: str) -> bool:
    try:
        text = (Path(root) / "INFO_UF2.TXT").read_text(encoding="utf-8", errors="replace").upper()
    except OSError:
        return False
    return any(mark in text for mark in BOOTLOADER_MARKS)


def find_uf2_drive(volumes: Optional[list[tuple[str, str]]] = None) -> Optional[Path]:
    """Диск платы в BOOTSEL: метка RPI-RP2 или INFO_UF2.TXT с упоминанием RP2040 / RPI-RP2."""
    for root, label in list_volumes() if volumes is None else volumes:
        if label.upper() == UF2_LABEL or _is_pico_info(root):
            return Path(root)
    return None


def _wait_drive(seconds: float) -> Optional[Path]:
    end = time.monotonic() + seconds
    while True:
        drive = find_uf2_drive()
        if drive or time.monotonic() >= end:
            return drive
        time.sleep(0.5)


def _reset_to_bootsel(port: str) -> None:
    """Открытие порта на 1200 бод — arduino-pico перезагружает плату в BOOTSEL."""
    try:
        ser = serial.Serial(port, 1200)
        time.sleep(0.3)             # драйверу нужно заметить скорость до закрытия порта
        ser.close()
    except (serial.SerialException, OSError) as exc:
        log.warning("Сброс через %s не удался: %s", port, exc)


def _drive_vanished() -> bool:
    """Диск после записи исчезает (плата перезагрузилась). Опрашиваем недолго."""
    for _ in range(VANISH_POLLS):
        if find_uf2_drive() is None:
            return True
        time.sleep(0.5)
    return False


def _wait_port(device: DeviceReader, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while True:
        if device.target_port():
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(0.5)


def flash_uf2(device: DeviceReader, progress: Callable[[str], None]) -> None:
    """Прошить готовым .uf2 без arduino-cli: скопировать файл на диск RPI-RP2."""
    with device.suspended():
        port = device.target_port()
        drive = find_uf2_drive()
        if not drive and port:
            progress(tr("Restarting the controller in boot mode…"))
            _reset_to_bootsel(port)
        elif not drive:
            progress(tr("Hold BOOTSEL and connect the board to USB without releasing the button…"))
        drive = drive or _wait_drive(DRIVE_WAIT)
        if not drive:
            raise FlashError(tr("The RPI-RP2 drive did not appear. Hold BOOTSEL, connect the board to USB, "
                                "release the button and click Flash again"))
        progress(tr("Copying the firmware to the controller drive - do not unplug it…"))
        log.info("Копирую %s на %s", UF2_FILE.name, drive)
        try:
            shutil.copyfile(UF2_FILE, drive / UF2_FILE.name)
        except OSError as exc:
            # записав файл, плата сразу перезагружается и диск исчезает — копирование может кончиться ошибкой
            if not _drive_vanished():
                raise FlashError(tr("could not write to drive {drive}: {error}", drive=drive, error=exc)) from None
            log.info("Диск исчез во время копирования — считаем записанным (%s)", exc)
        progress(tr("Waiting for the controller to restart…"))
        if not _wait_port(device, PORT_WAIT):
            raise FlashError(tr("The drive disappeared, but the board did not show up as a COM port - "
                                "check that it reconnected (replug the USB cable if needed)"))


def build_uf2() -> Path:
    """Собрать скетч и положить результат в firmware/streamdeck.uf2 (нужен arduino-cli)."""
    cli = find_cli()
    out = Path(tempfile.mkdtemp(prefix="streamdeck-uf2-"))
    try:
        _run([*cli, "compile", "--fqbn", FQBN, "--output-dir", out, SKETCH], COMPILE_TIMEOUT)
        built = next(out.glob("*.uf2"), None)
        if not built:
            raise FlashError(tr("the build did not produce a .uf2 file"))
        shutil.copyfile(built, UF2_FILE)
    finally:
        shutil.rmtree(out, ignore_errors=True)
    return UF2_FILE


def flash(device: DeviceReader, progress: Callable[[str], None]) -> None:
    """Собрать и загрузить прошивку. FlashError — что пошло не так."""
    try:
        cli = find_cli()
    except FlashError:
        if not UF2_FILE.is_file():
            raise
        log.info("arduino-cli нет — прошиваю готовым %s", UF2_FILE.name)
        flash_uf2(device, progress)
        return
    if not (SKETCH / "streamdeck.ino").is_file():
        # скетча нет (папку переименовали/убрали): с .uf2 шьём им, без него — понятная ошибка вместо текста arduino-cli
        if not UF2_FILE.is_file():
            raise FlashError(tr("neither the firmware source (firmware/streamdeck) nor the prebuilt firmware/streamdeck.uf2 was found"))
        log.info("скетча нет — прошиваю готовым %s", UF2_FILE.name)
        flash_uf2(device, progress)
        return
    progress(tr("Building the firmware… the first time may take a few minutes"))
    _run([*cli, "compile", "--fqbn", FQBN, "--build-path", BUILD_DIR, SKETCH], COMPILE_TIMEOUT)
    progress(tr("Uploading to the controller - do not unplug it…"))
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
            done(True, tr("Firmware uploaded, the controller will reconnect on its own"))

    threading.Thread(target=job, name="Firmware", daemon=True).start()


if __name__ == "__main__":
    import sys

    if "--build-uf2" in sys.argv:
        try:
            result = build_uf2()
        except FlashError as exc:
            sys.exit(f"Ошибка: {exc}")
        print(f"Готово: {result} ({result.stat().st_size} байт)")
    else:
        print("py app/firmware.py --build-uf2 — пересобрать firmware/streamdeck.uf2")
