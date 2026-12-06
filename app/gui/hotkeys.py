"""Глобальные горячие клавиши программы (работают, даже когда окно не в фокусе или скрыто в трее).

Windows RegisterHotKey с hwnd = NULL: сообщение WM_HOTKEY приходит в очередь главного потока,
его ловит фильтр системных событий Qt. Если сочетание уже занято другой программой,
RegisterHotKey вернёт ошибку — показываем это в «Настройках».

  Ctrl+Alt+D      — открыть окно настройки
  Ctrl+Alt+1…9    — включить пресет по порядку
"""

import ctypes
import logging
from ctypes import wintypes
from typing import Callable, Optional

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal
from PySide6.QtWidgets import QApplication

from i18n import tr

log = logging.getLogger("gui")

WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
ERROR_HOTKEY_ALREADY_REGISTERED = 1409

OPEN_ID = 1
PRESET_BASE_ID = 10          # пресет N — id 10 + N
PRESET_HOTKEYS = 9
OPEN_TEXT = "Ctrl+Alt+D"
PRESETS_TEXT = "Ctrl+Alt+1…9"

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]


class _Filter(QAbstractNativeEventFilter):
    def __init__(self, on_hotkey: Callable[[int], None]):
        super().__init__()
        self._on_hotkey = on_hotkey

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) in (b"windows_dispatcher_MSG", b"windows_generic_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.hWnd is None:
                self._on_hotkey(int(msg.wParam))
                return True, 0
        return False, 0


class GlobalHotkeys(QObject):
    open_requested = Signal()
    preset_requested = Signal(int)     # номер пресета по порядку, с 1

    def __init__(self):
        super().__init__()
        self._registered: set[int] = set()
        self._filter = _Filter(self._dispatch)
        QApplication.instance().installNativeEventFilter(self._filter)

    def set_open(self, enabled: bool) -> Optional[str]:
        """Включить/выключить Ctrl+Alt+D. Вернуть текст ошибки или None."""
        self._unregister([OPEN_ID])
        if not enabled:
            return None
        return self._register(OPEN_ID, ord("D"), OPEN_TEXT)

    def set_presets(self, enabled: bool) -> Optional[str]:
        """Включить/выключить Ctrl+Alt+1…9. Ошибка — какие сочетания заняты (остальные работают)."""
        ids = [PRESET_BASE_ID + n for n in range(1, PRESET_HOTKEYS + 1)]
        self._unregister(ids)
        if not enabled:
            return None
        busy = [f"Ctrl+Alt+{n}" for n in range(1, PRESET_HOTKEYS + 1)
                if self._register(PRESET_BASE_ID + n, ord(str(n)), f"Ctrl+Alt+{n}")]
        return tr("in use by another program: {keys}", keys=", ".join(busy)) if busy else None

    def unregister_all(self) -> None:
        self._unregister(list(self._registered))

    # --- внутреннее ---

    def _register(self, hotkey_id: int, vk: int, text: str) -> Optional[str]:
        if _user32.RegisterHotKey(None, hotkey_id, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, vk):
            self._registered.add(hotkey_id)
            return None
        error = ctypes.get_last_error()
        log.warning("Горячая клавиша %s не зарегистрирована (ошибка %d)", text, error)
        return (tr("in use by another program") if error == ERROR_HOTKEY_ALREADY_REGISTERED
                else tr("failed (Windows error {error})", error=error))

    def _unregister(self, ids: list[int]) -> None:
        for hotkey_id in ids:
            if hotkey_id in self._registered:
                _user32.UnregisterHotKey(None, hotkey_id)
                self._registered.discard(hotkey_id)

    def _dispatch(self, hotkey_id: int) -> None:
        if hotkey_id == OPEN_ID:
            self.open_requested.emit()
        elif PRESET_BASE_ID < hotkey_id <= PRESET_BASE_ID + PRESET_HOTKEYS:
            self.preset_requested.emit(hotkey_id - PRESET_BASE_ID)
