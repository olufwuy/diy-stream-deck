"""Самопроверка записи клавиш (хук подменён, кроме одной настоящей установки): py app/test_key_recorder.py"""

import ctypes
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))

import shiboken6  # noqa: E402
from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gui import key_recorder as kr  # noqa: E402

app = QApplication.instance() or QApplication([])
ALT, TAB, LWIN, D, RCTRL, ESC, A = 0x12, 0x09, 0x5B, 0x44, 0xA3, 0x1B, 0x41
DOWN, UP = kr.WM_KEYDOWN, kr.WM_KEYUP


def pump():
    for _ in range(3):
        app.processEvents()


# --- настоящий хук: поставить и снять один раз ---
real_set, real_unset = kr._set_hook, kr._unset_hook
if sys.platform == "win32":
    kr._install()
    assert kr._hook
    kr._unhook()
    assert kr._hook is None

# --- дальше хук подменён ---
log = []
kr._set_hook = lambda: log.append("set") or 1
kr._unset_hook = lambda h: log.append("unset")


def key(vk, down, flags=0):
    r = kr._handle(DOWN if down else UP, vk, flags)
    pump()
    return r


def new():
    rec = kr.KeyRecorder()
    out = []
    rec.recorded.connect(out.append)
    return rec, out


r, out = new()
r.start()
assert kr._hook and log == ["set"]
assert key(ALT, True) and key(ALT, True)           # повтор не ломает запись
assert key(TAB, True)
assert out == ["alt+tab"] and kr._hook             # ждём отпускания клавиш
assert key(ALT, False) and kr._hook
assert key(TAB, False) and not kr._hook
assert log == ["set", "unset"]
assert not key(TAB, False)                         # посторонний key-up пропускаем

for vks, want in (([LWIN, D], "win+d"), ([LWIN], "win"), ([RCTRL], "rctrl")):
    out.clear()
    r.start()
    for v in vks:
        key(v, True)
    for v in reversed(vks):
        key(v, False)
    assert out == [want], (out, want)
    assert not kr._hook and not r.active

# сигналы приходят отложенно
out.clear()
r.start()
kr._handle(DOWN, A, 0)
assert out == []
pump()
assert out == ["a"]
key(A, False)

# Esc без модификаторов — отмена
out.clear()
r.start()
key(ESC, True)
assert out == [] and not r.active and kr._hook     # хук ждёт key-up Esc
key(ESC, False)
assert not kr._hook

# cancel снимает хук; после него всё работает
r.start()
key(ALT, True)
r.cancel()
assert not kr._hook and not r.active
r.start()
assert kr._hook and r.active
assert not key(A, True, flags=kr.LLKHF_INJECTED)   # инжектированное не учитывается
assert out == []
key(A, True)
assert out == ["a"]
key(A, False)

# повторный start() во время хвоста: хук и набор нажатых переиспользуются
out.clear()
r.start()
key(ALT, True)
key(TAB, True)                                     # alt+tab записан, alt и tab ещё зажаты
assert kr._hook and kr._down == {ALT, TAB}
n = log.count("set")
r2, out2 = new()
r2.start()
assert log.count("set") == n and kr._hook and kr._down == {ALT, TAB}
assert key(TAB, True) is True                      # всё ещё зажат — повтор, не событие
assert out2 == []
key(ALT, False)
key(TAB, False)
assert kr._hook                                    # r2 ещё записывает
r2.cancel()
assert not kr._hook

# удаление рекордера во время записи: хук снят, клавиши не глотаются
r3, _ = new()
r3.start()
assert kr._hook
shiboken6.delete(r3)
pump()
assert not kr._hook
assert not kr._handle(DOWN, A, 0)

r4, _ = new()
r4.start()
r4.deleteLater()
app.sendPostedEvents(None, QEvent.DeferredDelete.value)   # без цикла событий deleteLater сам не сработает
pump()
assert not kr._hook

# отложенное снятие не трогает запись, начатую в тот же тик
r5, _ = new()
r5.start()
key(ALT, True)
key(A, True)                                       # alt+a записано, хвост ждёт отпускания
kr._handle(UP, ALT, 0)
kr._handle(UP, A, 0)                               # последний key-up — снятие отложено
r6, _ = new()
r6.start()                                         # новая запись до тика
pump()
assert kr._hook                                    # хук остался для r6
r6.cancel()
assert not kr._hook

# настоящий колбэк: разбор KBDLLHOOKSTRUCT и флага INJECTED
if sys.platform == "win32":
    r5, out5 = new()
    r5.start()

    def call(vk, flags):
        st = kr.KBDLLHOOKSTRUCT(vk, 0, flags, 0, 0)
        res = kr._callback(kr.HC_ACTION, DOWN, ctypes.addressof(st))
        pump()
        return res

    assert call(A, kr.LLKHF_INJECTED) != 1 and out5 == []
    assert call(A, 0) == 1 and out5 == ["a"]
    r5.cancel()
    kr._unhook()

# запасной путь: хук не встал — запись через eventFilter
kr._set_hook = lambda: None
r6, out6 = new()
r6.start()
assert not kr._hook and r6.active
r6.eventFilter(None, QKeyEvent(QEvent.KeyPress, Qt.Key_A, Qt.NoModifier, 0, A, 0))
assert out6 == ["a"] and not r6.active

kr._set_hook, kr._unset_hook = real_set, real_unset
assert not kr._hook
print("test_key_recorder OK")
