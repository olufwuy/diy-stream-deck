"""Самопроверка прошивки без платы и arduino-cli: py app/test_firmware.py"""

import time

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


def main() -> None:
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

    firmware.find_cli = lambda: ["cli"]
    firmware._run = run
    for fail, expected in (("", [("compile", 1, None), ("upload", 0, "COM99")]),
                           ("compile", [("compile", 1, None)]),               # порт не трогали
                           ("upload", [("compile", 1, None), ("upload", 0, "COM99")])):
        calls.clear()
        try:
            firmware.flash(reader, lambda text: None)
        except firmware.FlashError:
            assert fail
        else:
            assert not fail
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
