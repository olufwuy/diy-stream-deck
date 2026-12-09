"""Запись клавиши или комбинации с клавиатуры → строка для config.json ("ctrl+shift+m").

Пока идёт запись, ставится низкоуровневый хук клавиатуры Windows (WH_KEYBOARD_LL): он видит клавиши
раньше системы и глотает их, поэтому можно записать Alt+Tab, Win+D, Alt+F4, одиночный Win.
Нельзя только то, что Windows перехватывает на уровне ядра: Ctrl+Alt+Del и Win+L.
Нажатия, посланные программно (флаг INJECTED: макросы, keys.py), хук пропускает.
Хук один на весь модуль и не зависит от жизни рекордера: если рекордер удалён, хук снимается.
Если хук поставить не удалось — работает фильтр событий Qt (системные сочетания тогда не записать).

Комбинация фиксируется на первой обычной клавише (с зажатыми модификаторами). Если отпустить
одни модификаторы — записываются они (например "rctrl" для push-to-talk).
Esc без модификаторов — отмена; клик мышью или уход из окна — тоже отмена.

Хук держится и после записи, пока не отпущены все клавиши, нажатые во время неё: иначе одинокий
key-up Alt/Win уйдёт в систему и откроет меню/«Пуск». Подстраховка — снятие хука через ~3 с.

Код клавиши — VK, тот же, которым keys.py потом нажимает клавишу, поэтому запись не зависит
от раскладки (Ctrl+С в русской = ctrl+c).
"""

import ctypes
import functools
import logging
import sys
import weakref
from ctypes import wintypes
from typing import Optional

from PySide6.QtCore import QEvent, QObject, QTimer, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication
import shiboken6

log = logging.getLogger("gui")

VK_ESCAPE = 0x1B
WH_KEYBOARD_LL, HC_ACTION = 13, 0
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
LLKHF_INJECTED = 0x10
HOOK_TAIL_MS = 3000          # через сколько снять хук, даже если клавиши не отпущены


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


if sys.platform == "win32":
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t)
    _user32.SetWindowsHookExW.argtypes = [ctypes.c_int, _HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
    _user32.SetWindowsHookExW.restype = ctypes.c_void_p
    _user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
    _user32.UnhookWindowsHookEx.restype = wintypes.BOOL
    _user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t]
    _user32.CallNextHookEx.restype = ctypes.c_ssize_t
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    _kernel32.GetModuleHandleW.restype = wintypes.HMODULE

# --- единственный хук на модуль ---
_hook = None             # хэндл хука (None — не стоит)
_owner = None            # weakref на KeyRecorder, которому достаются клавиши
_owner_token = None      # метка того же владельца для destroyed (не держит сам объект)
_down: set[int] = set()  # VK, нажатые при хуке и ещё не отпущенные (живёт вместе с хуком)
_tail_timer: Optional[QTimer] = None


def _set_hook():
    """Поставить хук, вернуть хэндл или None (в тесте подменяется)."""
    if sys.platform != "win32":
        return None
    h = _user32.SetWindowsHookExW(WH_KEYBOARD_LL, _proc, _kernel32.GetModuleHandleW(None), 0)
    if not h:
        log.warning("SetWindowsHookEx failed, error %s", ctypes.get_last_error())
    return h or None


def _unset_hook(h) -> None:
    if not _user32.UnhookWindowsHookEx(h):
        log.warning("UnhookWindowsHookEx failed, error %s", ctypes.get_last_error())


def _install() -> None:
    global _hook, _tail_timer
    if _hook:
        return
    try:
        _hook = _set_hook()
    except Exception:
        log.exception("keyboard hook")
        return
    if _tail_timer is None:                          # страховочный таймер и выход — один раз на модуль
        app = QApplication.instance()
        _tail_timer = QTimer(app)
        _tail_timer.setSingleShot(True)
        _tail_timer.setInterval(HOOK_TAIL_MS)
        _tail_timer.timeout.connect(_unhook)
        app.aboutToQuit.connect(_unhook)


def _unhook() -> None:
    global _hook
    if _tail_timer is not None:
        _tail_timer.stop()
    h, _hook = _hook, None
    _down.clear()
    if h:
        _unset_hook(h)


def _unhook_if_idle() -> None:
    """Отложенное снятие: за тик могла начаться новая запись — тогда хук ей ещё нужен."""
    owner = _owner_alive()
    if owner is None or (not owner._active and not _down):
        _unhook()


def _owner_alive():
    obj = _owner() if _owner else None
    return obj if obj is not None and shiboken6.isValid(obj) else None


def _on_owner_destroyed(token, *_) -> None:
    # Во время destroyed обёртка ещё «жива» (isValid), поэтому сверяем метку владельца, а не weakref.
    if _hook and _owner_token is token:
        _unhook()


def _handle(wparam: int, vk: int, flags: int) -> bool:
    """Событие хука. True — проглотить. Только состояние: сигналы и снятие хука — отложенно."""
    if flags & LLKHF_INJECTED:
        return False
    owner = _owner_alive()
    if owner is None:                                # владелец удалён — хук больше никому не нужен
        QTimer.singleShot(0, _unhook_if_idle)
        return False
    if wparam in (WM_KEYDOWN, WM_SYSKEYDOWN):
        if not owner._active:
            return False
        if vk not in _down:                          # повтор (vk уже зажата) глотаем без обработки
            _down.add(vk)
            owner._later(owner._on_down, vk)
        return True
    if wparam in (WM_KEYUP, WM_SYSKEYUP) and vk in _down:
        _down.discard(vk)
        if owner._active:
            owner._later(owner._on_up, vk)
        elif not _down:
            QTimer.singleShot(0, _unhook_if_idle)
        return True
    return False


def _callback(code, wparam, lparam):
    try:
        if code == HC_ACTION:
            kb = KBDLLHOOKSTRUCT.from_address(lparam)
            if _handle(wparam, kb.vkCode, kb.flags):
                return 1
    except Exception:
        log.exception("keyboard hook callback")
    return _user32.CallNextHookEx(None, code, wparam, lparam)


# один раз на всё время жизни процесса: ctypes-thunk не освобождается, пока Windows может вызвать его
_proc = _HOOKPROC(_callback) if sys.platform == "win32" else None

# VK → имя модификатора (общие коды Windows и левые/правые)
_MODIFIERS = {
    0x11: "ctrl", 0xA2: "ctrl", 0xA3: "rctrl",
    0x10: "shift", 0xA0: "shift", 0xA1: "rshift",
    0x12: "alt", 0xA4: "alt", 0xA5: "ralt",
    0x5B: "win", 0x5C: "rwin",
}
MODIFIER_ORDER = ("ctrl", "rctrl", "shift", "rshift", "alt", "ralt", "win", "rwin")

# VK → каноническое имя из keys.py для обычных клавиш
_NAMES = {
    0x0D: "enter", 0x1B: "esc", 0x09: "tab", 0x20: "space", 0x08: "backspace",
    0x2E: "delete", 0x2D: "insert", 0x24: "home", 0x23: "end", 0x21: "pageup", 0x22: "pagedown",
    0x25: "left", 0x26: "up", 0x27: "right", 0x28: "down",
    0x14: "capslock", 0x2C: "printscreen", 0x13: "pause", 0x90: "numlock", 0x91: "scrolllock",
    0x5D: "menu",
    0x6A: "nummul", 0x6B: "numadd", 0x6D: "numsub", 0x6E: "numdec", 0x6F: "numdiv",
    0xAD: "volume_mute", 0xAE: "volume_down", 0xAF: "volume_up",
    0xB0: "next_track", 0xB1: "prev_track", 0xB2: "stop_media", 0xB3: "play_pause",
    0xBD: "minus", 0xBB: "equals", 0xBC: "comma", 0xBE: "period", 0xBF: "slash", 0xC0: "backtick",
    0xDB: "lbracket", 0xDC: "backslash", 0xDD: "rbracket", 0xBA: "semicolon", 0xDE: "quote",
}
_NAMES.update({0x41 + i: chr(ord("a") + i) for i in range(26)})     # a..z
_NAMES.update({0x30 + i: str(i) for i in range(10)})               # 0..9
_NAMES.update({0x70 + i: f"f{i + 1}" for i in range(24)})          # f1..f24
_NAMES.update({0x60 + i: f"num{i}" for i in range(10)})            # num0..num9


def vk_to_name(vk: int) -> Optional[str]:
    return _MODIFIERS.get(vk) or _NAMES.get(vk)


def combo_text(modifiers: set[str], key: Optional[str] = None) -> str:
    parts = [m for m in MODIFIER_ORDER if m in modifiers]
    if key:
        parts.append(key)
    return "+".join(parts)


class KeyRecorder(QObject):
    recorded = Signal(str)          # готовая строка клавиш
    preview = Signal(str)           # что зажато сейчас (для подписи на кнопке)
    active_changed = Signal(bool)

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)
        self._active = False
        self._held: set[str] = set()     # зажатые сейчас модификаторы
        self._peak: set[str] = set()     # все модификаторы, зажатые за эту попытку
        self._token = object()
        self.destroyed.connect(functools.partial(_on_owner_destroyed, self._token))

    @property
    def active(self) -> bool:
        return self._active

    def start(self) -> None:
        global _owner, _owner_token
        if self._active:
            return
        self._active = True
        self._held.clear()
        self._peak.clear()
        _owner = weakref.ref(self)
        _owner_token = self._token
        if _tail_timer is not None:
            _tail_timer.stop()
        _install()                                   # если хук ещё стоит (хвост) — переиспользуется
        QApplication.instance().installEventFilter(self)
        self.active_changed.emit(True)

    def cancel(self) -> None:
        self._stop(tail=False)

    def _stop(self, tail: bool = True) -> None:
        """tail=True: хук оставить, пока не отпустят нажатые клавиши (но не дольше HOOK_TAIL_MS)."""
        if self._active:
            self._active = False
            QApplication.instance().removeEventFilter(self)
            self.active_changed.emit(False)
        if not _hook or _owner_alive() is not self:
            return
        if tail and _down:
            _tail_timer.start()
        else:
            _unhook()

    def _finish(self, text: str) -> None:
        self._stop()
        if text:
            self.recorded.emit(text)

    def _later(self, fn, *args) -> None:
        """Вызвать позже в главном потоке (из хука нельзя: лимит ~300 мс); не вызовется после удаления self."""
        QTimer.singleShot(0, self, lambda: fn(*args))

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        kind = event.type()
        if kind == QEvent.ShortcutOverride:          # не дать сработать горячим клавишам окна
            event.accept()
            return True
        if kind == QEvent.KeyPress:
            self._on_press(event)
            return True
        if kind == QEvent.KeyRelease:
            self._on_release(event)
            return True
        if kind == QEvent.MouseButtonPress:
            self._stop(tail=False)                   # клик — отмена, клик проходит дальше
        elif kind == QEvent.ApplicationDeactivate:
            self._stop()                             # уход из окна — отмена; хук ждёт отпускания клавиш
        return False

    def _on_press(self, event: QKeyEvent) -> None:
        if not event.isAutoRepeat():
            self._on_down(event.nativeVirtualKey())

    def _on_release(self, event: QKeyEvent) -> None:
        if not event.isAutoRepeat():
            self._on_up(event.nativeVirtualKey())

    def _on_down(self, vk: int) -> None:
        if not self._active:
            return
        if vk == VK_ESCAPE and not self._held:
            self._stop()
            return
        name = vk_to_name(vk)
        if name is None:
            return                                   # неизвестная клавиша — ждём другую
        if vk in _MODIFIERS:
            self._held.add(name)
            self._peak.add(name)
            self.preview.emit(combo_text(self._held))
            return
        self._finish(combo_text(self._held, name))

    def _on_up(self, vk: int) -> None:
        name = _MODIFIERS.get(vk)
        if name is None or not self._active:
            return
        self._held.discard(name)
        if not self._held and self._peak:            # отпустили одни модификаторы — записываем их
            self._finish(combo_text(self._peak))
        else:
            self.preview.emit(combo_text(self._held))
