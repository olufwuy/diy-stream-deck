"""Самопроверка прошивки без платы и arduino-cli: py app/test_firmware.py"""

import tempfile
import time
from pathlib import Path

import device
import firmware
import i18n

i18n.set_language("ru")      # тексты ошибок сверяются по-русски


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


def check_find_uf2_drive() -> None:
    """Диск RPI-RP2 ищется по метке или по INFO_UF2.TXT в подставленном списке томов."""
    assert firmware.find_uf2_drive([]) is None
    assert firmware.find_uf2_drive([("C:\\", "Windows"), ("D:\\", "Data")]) is None
    assert firmware.find_uf2_drive([("C:\\", ""), ("E:\\", "rpi-rp2")]) == Path("E:\\")
    with tempfile.TemporaryDirectory() as tmp:
        assert firmware.find_uf2_drive([(tmp, "X")]) is None
        (Path(tmp) / "INFO_UF2.TXT").write_text("UF2 Bootloader of SomeOtherBoard", encoding="utf-8")
        assert firmware.find_uf2_drive([(tmp, "X")]) is None        # чужой загрузчик
        (Path(tmp) / "INFO_UF2.TXT").write_text("UF2 Bootloader v3 - Model: Raspberry Pi RP2040", encoding="utf-8")
        assert firmware.find_uf2_drive([(tmp, "X")]) == Path(tmp)


def check_uf2_fallback() -> None:
    """cli есть — прежний путь; cli нет, .uf2 есть — копирование на диск; нет ни того ни другого — ошибка."""
    saved = firmware.find_cli, firmware.UF2_FILE, firmware.find_uf2_drive, firmware._reset_to_bootsel
    saved_sketch = firmware.SKETCH
    saved_wait = firmware.DRIVE_WAIT, firmware.PORT_WAIT, firmware.VANISH_POLLS, firmware.shutil.copyfile

    def no_cli():
        raise firmware.FlashError("нет инструментов прошивки")

    class Dev:
        port = "COM7"

        def suspended(self):
            return FakeSerial()

        def target_port(self):
            return self.port

    try:
        with tempfile.TemporaryDirectory() as tmp:
            uf2, disk = Path(tmp) / "fw.uf2", Path(tmp) / "disk"
            disk.mkdir()
            uf2.write_bytes(b"UF2")
            firmware.UF2_FILE = uf2
            firmware.DRIVE_WAIT = firmware.PORT_WAIT = 0
            firmware.VANISH_POLLS = 2
            resets, messages = [], []
            firmware._reset_to_bootsel = resets.append
            firmware.find_cli = no_cli

            firmware.find_uf2_drive = lambda volumes=None: None          # ни cli, ни .uf2, ни диска
            uf2.unlink()
            try:
                firmware.flash(Dev(), messages.append)
            except firmware.FlashError as exc:
                assert "инструментов" in str(exc)
            else:
                raise AssertionError("ждали ошибку")
            uf2.write_bytes(b"UF2")

            try:                                                          # .uf2 есть, диск не появился
                firmware.flash(Dev(), messages.append)
            except firmware.FlashError as exc:
                assert "RPI-RP2" in str(exc)
            else:
                raise AssertionError("ждали ошибку")
            assert resets == ["COM7"], resets                             # порт есть — сбросили в BOOTSEL
            dev = Dev()
            dev.port = None
            resets.clear(), messages.clear()
            try:
                firmware.flash(dev, messages.append)
            except firmware.FlashError:
                pass
            assert not resets and "BOOTSEL" in messages[0], (resets, messages)   # порта нет — ждём руками

            firmware.find_uf2_drive = lambda volumes=None: disk          # диск есть — файл скопирован
            resets.clear()
            firmware.flash(Dev(), messages.append)
            assert (disk / "fw.uf2").read_bytes() == b"UF2" and not resets

            def broken_copy(src, dst):
                raise OSError("диск отвалился")

            firmware.shutil.copyfile = broken_copy
            try:                                                          # ошибка копирования, диск на месте
                firmware.flash(Dev(), messages.append)
            except firmware.FlashError as exc:
                assert "не удалось записать" in str(exc)
            else:
                raise AssertionError("ждали ошибку")
            state = {"gone": False}
            firmware.find_uf2_drive = lambda volumes=None: None if state["gone"] else disk
            real_sleep = firmware.time.sleep
            firmware.time.sleep = lambda sec: state.update(gone=True)     # диск пропадает при опросе
            try:
                firmware.flash(Dev(), messages.append)                    # пропал и порт есть — успех
                dev = Dev()
                dev.port = None
                state["gone"] = False
                try:
                    firmware.flash(dev, messages.append)                  # пропал, порта нет — мягкая ошибка
                except firmware.FlashError as exc:
                    assert "проверьте" in str(exc)
                else:
                    raise AssertionError("ждали сообщение")
            finally:
                firmware.time.sleep = real_sleep
            firmware.shutil.copyfile = saved_wait[-1]
            firmware.find_uf2_drive = lambda volumes=None: disk

            firmware.find_cli = lambda: ["cli"]                           # cli есть — .uf2 не трогаем
            sketch = Path(tmp) / "sketch"
            sketch.mkdir()
            (sketch / "streamdeck.ino").write_text("")
            firmware.SKETCH = sketch
            ran = []
            saved_run = firmware._run
            firmware._run = lambda command, timeout: ran.append(command)
            try:
                (disk / "fw.uf2").unlink()
                firmware.flash(Dev(), messages.append)
                assert ran and not (disk / "fw.uf2").exists()

                firmware.SKETCH = Path(tmp) / "missing"                   # cli есть, скетча нет, .uf2 есть
                ran.clear()
                firmware.flash(Dev(), messages.append)
                assert not ran and (disk / "fw.uf2").read_bytes() == b"UF2"

                uf2.unlink()                                              # ни скетча, ни .uf2
                try:
                    firmware.flash(Dev(), messages.append)
                except firmware.FlashError as exc:
                    assert "исходника" in str(exc) and "arduino-cli" not in str(exc)
                else:
                    raise AssertionError("ждали ошибку")
                assert not ran
            finally:
                firmware._run = saved_run
                firmware.SKETCH = saved_sketch
    finally:
        firmware.find_cli, firmware.UF2_FILE, firmware.find_uf2_drive, firmware._reset_to_bootsel = saved
        firmware.DRIVE_WAIT, firmware.PORT_WAIT, firmware.VANISH_POLLS, firmware.shutil.copyfile = saved_wait


def main() -> None:
    check_find_cli()
    check_find_uf2_drive()
    check_uf2_fallback()
    assert firmware.UF2_FILE.is_file() and firmware.UF2_FILE.stat().st_size > 0   # готовый .uf2 лежит в репозитории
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
    # ответы платы на команды (шаг 8d) — не события кнопок
    for line in (b"OK\r\n", b"ERR\n", b"V1\n", b"K1 03 10\n", b"E2\n", b"C3 00E9\n"):
        assert device.parse_line(line) is None, line
    assert device.parse_line(b"D3\r\n") == (3, True)
    print("OK")


if __name__ == "__main__":
    main()
