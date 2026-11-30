"""Запись клавиши или комбинации с клавиатуры → строка для config.json ("ctrl+shift+m").

Пока идёт запись, все нажатия в окне программы перехватываются (фильтр событий на всё приложение).
Комбинация фиксируется на первой обычной клавише (с зажатыми модификаторами). Если отпустить
одни модификаторы — записываются они (например "rctrl" для push-to-talk).
Esc без модификаторов — отмена; клик мышью или уход из окна — тоже отмена.

Код клавиши берём из nativeVirtualKey — тот же VK, которым keys.py потом нажимает клавишу,
поэтому запись не зависит от раскладки (Ctrl+С в русской = ctrl+c).
Ограничение Windows: сочетания, которые система обрабатывает сама (Alt+Tab, Win+L, Ctrl+Alt+Del,
Win+D…), записать нельзя — их можно вписать вручную.
"""

from typing import Optional

from PySide6.QtCore import QEvent, QObject, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

VK_ESCAPE = 0x1B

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

    @property
    def active(self) -> bool:
        return self._active

    def start(self) -> None:
        if self._active:
            return
        self._active = True
        self._held.clear()
        self._peak.clear()
        QApplication.instance().installEventFilter(self)
        self.active_changed.emit(True)

    def cancel(self) -> None:
        self._stop()

    def _stop(self) -> None:
        if not self._active:
            return
        self._active = False
        QApplication.instance().removeEventFilter(self)
        self.active_changed.emit(False)

    def _finish(self, text: str) -> None:
        self._stop()
        if text:
            self.recorded.emit(text)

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
        if kind in (QEvent.MouseButtonPress, QEvent.ApplicationDeactivate):
            self._stop()                             # клик/переключение окна — отмена, клик проходит дальше
        return False

    def _on_press(self, event: QKeyEvent) -> None:
        if event.isAutoRepeat():
            return
        vk = event.nativeVirtualKey()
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

    def _on_release(self, event: QKeyEvent) -> None:
        if event.isAutoRepeat():
            return
        name = _MODIFIERS.get(event.nativeVirtualKey())
        if name is None:
            return
        self._held.discard(name)
        if not self._held and self._peak:            # отпустили одни модификаторы — записываем их
            self._finish(combo_text(self._peak))
        else:
            self.preview.emit(combo_text(self._held))
