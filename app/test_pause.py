"""Самопроверка паузы HID (P1/P0) без платы: py app/test_pause.py"""

import logging
import threading

import device
from device import DeviceReader


class FakeSerial:
    def __init__(self):
        self.out = []

    def write(self, data):
        self.out.append(data)


events = []
flag = threading.Event()
rd = DeviceReader(lambda b, p: events.append((b, p)), suppress=flag)
t = [100.0]
rd._clock = lambda: t[0]
ser = FakeSerial()

rd._sync_pause(ser)
assert ser.out == [], "без флага ничего не шлём"

flag.set()
rd._sync_pause(ser)
assert ser.out == [b"P1\n"]
t[0] += 1.9
rd._sync_pause(ser)
assert ser.out == [b"P1\n"], "раньше 2 с не повторяем"
t[0] += 0.2
rd._sync_pause(ser)
assert ser.out == [b"P1\n", b"P1\n"], "через >=2 с продлеваем"

flag.clear()
rd._sync_pause(ser)
rd._sync_pause(ser)
assert ser.out[2:] == [b"P0\n"], "при снятии ровно один P0"

# ERR на P1 (старая прошивка): D/U не ломаются, лог один раз
records = []
h = logging.Handler()
h.emit = records.append
device.log.addHandler(h)
device.log.setLevel(logging.INFO)
flag.set()
rd._sync_pause(ser)
for _ in range(3):
    rd._on_reply("ERR")
rd._on_reply("OK")
assert len(records) == 1, records
assert device.parse_line(b"D3\r\n") == (3, True) and device.parse_line(b"OK\r\n") is None and device.parse_line(b"ERR\n") is None

print("OK")
