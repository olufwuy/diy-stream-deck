"""Мелочи Windows: тёмный заголовок окна нужного цвета и своя иконка на панели задач.

Рамку окна оставляем системной (Aero Snap, тень, изменение размера, скругления Windows 11
работают сами), но красим заголовок в цвет макета #0C0D0F через DWM.
На Windows 10 цвет заголовка не меняется — будет просто тёмный.
"""

import ctypes
import logging
from ctypes import wintypes

log = logging.getLogger("gui")

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36


def _colorref(hex_color: str) -> int:
    """"#RRGGBB" -> COLORREF (0x00BBGGRR)."""
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return r | (g << 8) | (b << 16)


def style_title_bar(hwnd: int, caption: str, text: str, border: str) -> None:
    try:
        dwmapi = ctypes.WinDLL("dwmapi")
    except OSError:
        return

    def set_attr(attr: int, value: int) -> None:
        data = wintypes.DWORD(value)
        # Ошибка тут не страшна (старая Windows) — просто останется стандартный вид.
        dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), attr, ctypes.byref(data), ctypes.sizeof(data))

    set_attr(DWMWA_USE_IMMERSIVE_DARK_MODE, 1)
    set_attr(DWMWA_CAPTION_COLOR, _colorref(caption))
    set_attr(DWMWA_TEXT_COLOR, _colorref(text))
    set_attr(DWMWA_BORDER_COLOR, _colorref(border))


def set_app_id(app_id: str) -> None:
    """Чтобы на панели задач была наша иконка, а не иконка python.exe."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except (AttributeError, OSError):
        log.debug("Не удалось задать AppUserModelID")
