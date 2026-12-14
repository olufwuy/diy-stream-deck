"""Связь с Pico: поиск по USB VID/PID, чтение событий кнопок, автопереподключение.

Протокол (115200, строки): "D<n>" — кнопка n нажата, "U<n>" — отпущена.
Пока выставлен suppress (тест кнопок), плате шлётся "P1" (пауза HID на 5 с) не реже раза в PAUSE_RENEW_SECONDS,
при снятии — один "P0". Плате также можно слать "G <8 пинов>" (назначение GP кнопкам 1-8, см. hidmap.pins_command)
и "L0"/"L1" (индикатор нажатия — светодиод на плате, см. hidmap.led_command).

Запуск отдельно для проверки:  py app/device.py
"""

import logging
import re
import threading
import time
from contextlib import contextmanager
from typing import Callable, Iterator, Optional

import serial
from serial.tools import list_ports

# Как Pico видна в USB: (VID, PID), PID None = любой.
#   2E8A — Raspberry Pi (стандартный USB-стек ядра arduino-pico / Pico SDK);
#   239A:CAFE — Adafruit, его подставляет arduino-pico при USB Stack «Adafruit TinyUSB».
PICO_USB_IDS = [
    (0x2E8A, None),
    (0x239A, 0xCAFE),
]
BAUDRATE = 115200
RETRY_SECONDS = 2.0        # как часто искать плату, если её нет
PAUSE_RENEW_SECONDS = 2.0  # аренда паузы HID на плате — 5 с, продлеваем с запасом
READ_TIMEOUT = 0.5         # чтобы поток быстро замечал stop()

EVENT_RE = re.compile(r"^([DU])([1-8])$")

log = logging.getLogger("device")

# on_event(button, pressed): button 1..8, pressed True = нажата, False = отпущена
EventCallback = Callable[[int, bool], None]
# on_status(port): имя COM-порта, когда подключились, None — когда связи нет
StatusCallback = Callable[[Optional[str]], None]


def find_pico_port() -> Optional[str]:
    """Вернуть COM-порт первой найденной Pico или None."""
    for port in list_ports.comports():
        for vid, pid in PICO_USB_IDS:
            if port.vid == vid and (pid is None or port.pid == pid):
                return port.device
    return None


def port_exists(port: str) -> bool:
    return any(info.device.upper() == port.upper() for info in list_ports.comports())


def parse_line(raw: bytes) -> Optional[tuple[int, bool]]:
    """b"D3\\r\\n" -> (3, True); мусор -> None."""
    line = raw.decode("ascii", errors="ignore").strip()
    match = EVENT_RE.match(line)
    if not match:
        return None
    kind, number = match.groups()
    return int(number), kind == "D"


class DeviceReader:
    """Фоновый поток: ищет Pico, читает события, переподключается сам."""

    def __init__(self, on_event: EventCallback, on_status: Optional[StatusCallback] = None,
                 suppress: Optional[threading.Event] = None):
        self._suppress = suppress or threading.Event()   # поднят — плате держим паузу HID
        self._clock = time.monotonic                     # подменяется в тестах
        self._pause_sent_at: Optional[float] = None      # когда послали последний P1; None — паузы у платы нет
        self._pause_err_logged = False
        self._on_event = on_event
        self._on_status = on_status or (lambda port: None)
        self._stop = threading.Event()
        self._reconnect = threading.Event()
        self._paused = threading.Event()       # порт нужен другому (прошивка)
        self._port_lock = threading.Lock()     # занят, пока порт открыт нами
        self._cmd_lock = threading.Lock()
        self._commands: Optional[list[str]] = None   # последний список строк для платы (hidmap)
        self._commands_dirty = False                 # его ещё не отправили в открытый порт
        self._busy_logged = False   # чтобы не писать «порт занят» каждые 2 с
        self._thread = threading.Thread(target=self._run, name="DeviceReader", daemon=True)
        self.port: Optional[str] = None
        self.busy_port: Optional[str] = None   # Pico найдена, но порт занят другой программой (для GUI)
        self.preferred_port: Optional[str] = None   # выбран вручную в GUI; None — искать Pico по VID/PID

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2)

    def is_alive(self) -> bool:
        return self._thread.is_alive()

    def reconnect(self) -> None:
        """Закрыть порт и подключиться заново (если сейчас подключены)."""
        self._reconnect.set()

    def set_commands(self, commands: list[str]) -> None:
        """Запомнить строки для платы (заменяет прежний список); поток порта отправит их сам:
        сразу после (пере)подключения и при каждом новом списке."""
        with self._cmd_lock:
            self._commands = list(commands)
            self._commands_dirty = True

    def _send_commands(self, ser, force: bool = False) -> None:
        with self._cmd_lock:
            if self._commands is None or not (force or self._commands_dirty):
                return
            lines = list(self._commands)
            self._commands_dirty = False
        ser.write(b"".join(line.encode("ascii") + b"\n" for line in lines))   # ошибка записи = обрыв связи, как при чтении
        log.info("Плате отправлено строк: %d", len(lines))

    def _sync_pause(self, ser) -> None:
        """P1 раз в PAUSE_RENEW_SECONDS, пока флаг поднят; один P0 при снятии."""
        now = self._clock()
        if self._suppress.is_set():
            if self._pause_sent_at is None or now - self._pause_sent_at >= PAUSE_RENEW_SECONDS:
                ser.write(b"P1\n")
                self._pause_sent_at = now
        elif self._pause_sent_at is not None:
            ser.write(b"P0\n")
            self._pause_sent_at = None

    def _on_reply(self, line: str) -> None:
        # Ответы OK/ERR не разбираем; ERR вскоре после P1 — скорее всего старая прошивка без паузы.
        # shortcut: ERR может быть и ответом на K/C/E из того же окна — это лишь строка в логе, поэтому «возможно».
        if (line == "ERR" and self._pause_sent_at is not None and not self._pause_err_logged
                and self._clock() - self._pause_sent_at < 1.0):
            self._pause_err_logged = True
            log.info("Плата ответила ERR вскоре после P1: возможно, прошивка без паузы HID — "
                     "кнопки режима KEY в тесте будут нажимать")

    def set_preferred_port(self, port: Optional[str]) -> None:
        """Выбрать порт вручную (None — снова авто). Если сейчас подключены к другому — переподключиться."""
        self.preferred_port = port or None
        if self.port and self.port != (self.preferred_port or find_pico_port()):
            self.reconnect()

    @contextmanager
    def suspended(self) -> Iterator[None]:
        """Закрыть порт и не открывать его до выхода из блока (на время прошивки)."""
        self._paused.set()
        try:
            with self._port_lock:
                yield
        finally:
            self._paused.clear()

    def target_port(self) -> Optional[str]:
        """Порт платы, с которой работаем (выбранный вручную или найденная Pico)."""
        return self._find_port()

    def _find_port(self) -> Optional[str]:
        if self.preferred_port:
            return self.preferred_port if port_exists(self.preferred_port) else None
        return find_pico_port()

    # --- внутреннее ---

    def _set_port(self, port: Optional[str]) -> None:
        if port != self.port:
            self.port = port
            self._on_status(port)

    def _run(self) -> None:
        searching_logged = False
        while not self._stop.is_set():
            port = self._find_port()
            if port is None:
                self.busy_port = None
                if not searching_logged:
                    what = self.preferred_port or "Pico"
                    log.info("%s не найден(а), ищу каждые %.0f с...", what, RETRY_SECONDS)
                    searching_logged = True
                self._stop.wait(RETRY_SECONDS)
                continue

            searching_logged = False
            self._reconnect.clear()
            if self._paused.is_set():
                self._stop.wait(READ_TIMEOUT)
                continue
            try:
                with self._port_lock:
                    reconnect = not self._paused.is_set() and self._read_port(port)
                if reconnect:
                    continue  # переподключение по просьбе — сразу ищем снова, без паузы
            except serial.SerialException as exc:
                # pyserial на Windows: "could not open port 'COM5': PermissionError(13, ...)"
                if "PermissionError" in str(exc):
                    self.busy_port = port
                    if not self._busy_logged:
                        log.warning("%s занят другой программой (ещё один main.py / монитор порта Arduino IDE?), "
                                    "жду, пока освободится", port)
                        self._busy_logged = True
                else:
                    log.warning("Связь с %s потеряна: %s", port, exc)
            finally:
                self._set_port(None)

            self._stop.wait(RETRY_SECONDS)

    def _read_port(self, port: str) -> bool:
        """Читать порт до ошибки или stop(). True — вышли по reconnect()."""
        # Прошивка шлёт события, только когда порт открыт с DTR.
        with serial.Serial(port, BAUDRATE, timeout=READ_TIMEOUT, write_timeout=1) as ser:
            ser.dtr = True
            self._busy_logged = False
            self.busy_port = None
            log.info("Подключено: %s", port)
            self._set_port(port)
            self._send_commands(ser, force=True)
            self._pause_sent_at = None   # у новой сессии платы паузы нет
            while not self._stop.is_set() and not self._paused.is_set():
                if self._reconnect.is_set():
                    log.info("Переподключаюсь к %s по запросу", port)
                    return True
                self._send_commands(ser)
                self._sync_pause(ser)
                raw = ser.readline()
                if not raw:
                    continue  # таймаут, просто проверяем stop и читаем дальше
                event = parse_line(raw)
                if event is None:
                    self._on_reply(raw.decode("ascii", errors="ignore").strip())
                    log.debug("Непонятная строка: %r", raw)
                    continue
                try:
                    self._on_event(*event)
                except Exception:
                    log.exception("Ошибка в обработчике события %s", event)
        return False


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    def print_event(button: int, pressed: bool) -> None:
        print(f"  кнопка {button}: {'нажата' if pressed else 'отпущена'}")

    def print_status(port: Optional[str]) -> None:
        print(f"[статус] {'подключено к ' + port if port else 'нет связи'}")

    reader = DeviceReader(print_event, print_status)
    reader.start()
    print("Жми кнопки. Выход — Ctrl+C.")
    try:
        while reader.is_alive():
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        reader.stop()
