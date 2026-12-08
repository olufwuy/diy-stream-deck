"""Самопроверка назначений для платы без платы: py app/test_hidmap.py"""

import logging
import time

import device
import hidmap
from hidmap import button_command as cmd


def key(keys, n=1):
    return cmd({"action": "key", "keys": keys, "mode": "key"}, n)


assert key("ctrl+shift+m", 3) == "K3 03 10"
assert key("a") == "K1 00 04"
assert key("f13") == "K1 00 68"
assert key("alt+tab") == "K1 04 2B"
assert key("win+1") == "K1 08 1E"
assert key("play_pause") == "C1 00CD"
assert key("volume_up", 2) == "C2 00E9"
assert key("ctrl+a+b") == "E1"
assert key("ctrl") == "E1"
assert key("rctrl+a") == "E1"
assert key("nonsense") == "E1"
assert cmd({"action": "key", "keys": "a", "mode": "event"}, 1) == "E1"
assert cmd({"action": "key", "keys": "a"}, 1) == "E1"
assert cmd({"action": "macro", "macro": "m", "mode": "key"}, 1) == "E1"
assert cmd(None, 1) == "E1"

# предупреждение — один раз на кнопку при сборке списка
records = []
handler = logging.Handler()
handler.emit = records.append
logging.getLogger("hidmap").addHandler(handler)
data = {"active_preset": "p", "presets": {"p": {"3": {"action": "key", "keys": "ctrl+shift+m", "mode": "key"},
                                                "4": {"action": "text", "text": "x", "mode": "key"}},
                                          "q": {}}}
lines = hidmap.preset_commands(data)
assert lines == ["E1", "E2", "K3 03 10", "E4", "E5", "E6", "E7", "E8", "S"], lines
assert len(records) == 1
assert hidmap.handled_by_device(lines, 3) and not hidmap.handled_by_device(lines, 4)
assert not hidmap.handled_by_device(lines, 9)
assert hidmap.preset_commands({}) == ["E%d" % n for n in range(1, 9)] + ["S"]


# DeviceReader: список уходит после подключения, при обновлении и после переподключения
class FakeSerial:
    writes = []
    fail = False

    def __init__(self, *args, **kwargs):
        self.dtr = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def write(self, data):
        if FakeSerial.fail:
            raise device.serial.SerialException("write failed")
        FakeSerial.writes.append(data.decode())

    def readline(self):
        time.sleep(0.02)
        return b"junk\r\n" if len(FakeSerial.writes) == 99 else b""


def wait(cond, what):
    for _ in range(200):
        if cond():
            return
        time.sleep(0.02)
    raise AssertionError(what)


device.serial.Serial = FakeSerial
device.find_pico_port = lambda: "COM99"
device.RETRY_SECONDS = 0.05
reader = device.DeviceReader(lambda b, p: None)
reader.set_commands(["E1", "S"])
reader.start()
try:
    wait(lambda: FakeSerial.writes == ["E1\nS\n"], "первая отправка")
    reader.set_commands(["K1 00 04", "S"])
    wait(lambda: FakeSerial.writes[-1] == "K1 00 04\nS\n", "обновление")
    reader.reconnect()
    wait(lambda: len(FakeSerial.writes) == 3 and FakeSerial.writes[-1] == "K1 00 04\nS\n", "после переподключения")
    FakeSerial.fail = True       # ошибка записи = обрыв связи
    reader.reconnect()
    wait(lambda: reader.port is None, "обрыв")
    FakeSerial.fail = False
    wait(lambda: len(FakeSerial.writes) == 4, "повтор после обрыва")
finally:
    reader.stop()

print("OK")
