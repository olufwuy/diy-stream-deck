"""Самопроверка прошивки без платы и arduino-cli: py app/test_firmware.py"""

import tempfile
import time
from pathlib import Path

import device
import firmware


class FakeSerial:
    opened = 0

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        FakeSerial.opened += 1
        return self

    def __exit__(self, *exc):
        FakeSerial.opened -= 1

    def readline(self):
        time.sleep(0.02)
        return b""


def _wait(condition) -> None:
    end = time.time() + 5
    while not condition():
        assert time.time() < end, "не дождались"
        time.sleep(0.01)


def check_find_cli() -> None:
    """Свой arduino-cli из TOOLS_DIR побеждает PATH и Arduino IDE; без него — прежний порядок."""
    saved = firmware.TOOLS_DIR, firmware.shutil.which
    try:
        with tempfile.TemporaryDirectory() as tmp:
            firmware.TOOLS_DIR = Path(tmp)
            firmware.shutil.which = lambda name: "PATH-cli"
            assert firmware.find_cli()[0] == "PATH-cli"            # своего нет — PATH
            (Path(tmp) / "arduino-cli.exe").write_bytes(b"")
            assert firmware.find_cli()[0] == "PATH-cli"            # exe есть, ядра нет — PATH
            (Path(tmp) / "data" / "packages" / "rp2040").mkdir(parents=True)
            assert firmware.find_cli() == [str(Path(tmp) / "arduino-cli.exe")]   # yaml ещё нет
            (Path(tmp) / "arduino-cli.yaml").write_text("x", encoding="utf-8")
            assert firmware.find_cli() == [str(Path(tmp) / "arduino-cli.exe"), "--config-file",
                                           str(Path(tmp) / "arduino-cli.yaml")]
    finally:
        firmware.TOOLS_DIR, firmware.shutil.which = saved


def main() -> None:
    check_find_cli()
    device.serial.Serial = FakeSerial
    device.find_pico_port = lambda: "COM99"
    reader = device.DeviceReader(lambda *event: None)
    reader.start()
    _wait(lambda: reader.port == "COM99")

    calls = []

    def run(command, timeout):
        step = "compile" if "compile" in command else "upload"
        port = command[command.index("--port") + 1] if step == "upload" else None
        calls.append((step, FakeSerial.opened, port))
        if fail == step:
            raise firmware.FlashError("сломалось")
        if fail == "nodrive" and port == "COM99":
            raise firmware.FlashError("Scanning for RP2040 devices\nNo drive to deploy.")

    firmware.find_cli = lambda: ["cli"]
    firmware._run = run
    for fail, expected in (("", [("compile", 1, None), ("upload", 0, "COM99")]),
                           ("compile", [("compile", 1, None)]),               # порт не трогали
                           ("upload", [("compile", 1, None), ("upload", 0, "COM99")]),
                           # диск не успел появиться — второй заход на диск, без сброса
                           ("nodrive", [("compile", 1, None), ("upload", 0, "COM99"),
                                        ("upload", 0, firmware.BOOTSEL_PORT)])):
        calls.clear()
        try:
            firmware.flash(reader, lambda text: None)
        except firmware.FlashError:
            assert fail
        else:
            assert fail in ("", "nodrive")
        assert calls == expected, (fail, calls)
        _wait(lambda: reader.port == "COM99")      # после прошивки (и после ошибки) подключаемся снова

    device.find_pico_port = lambda: None           # плата в BOOTSEL — порта нет
    reader.reconnect()
    _wait(lambda: reader.port is None)
    fail, _ = "", calls.clear()
    firmware.flash(reader, lambda text: None)
    assert calls[-1] == ("upload", 0, firmware.BOOTSEL_PORT), calls
    reader.stop()
    print("OK")


if __name__ == "__main__":
    main()
