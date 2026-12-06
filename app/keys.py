"""Нажатие клавиш и комбинаций через WinAPI SendInput.

Клавиши задаются строкой: "a", "f13", "ctrl+shift+m", "alt+tab", "volume_mute".
Используются коды виртуальных клавиш (VK), поэтому комбинации работают
при любой раскладке: "ctrl+c" — это Ctrl+C и в русской раскладке.

Библиотека `keyboard` не подошла: на русской раскладке она путает скан-коды
(например, "d" и "volume mute" получают один код).
"""

import ctypes
import logging
import time
from ctypes import wintypes

from i18n import tr

log = logging.getLogger("keys")

# --- таблица имён -> VK ---------------------------------------------------

_NAMED_VKS = {
    # модификаторы (общие имена = левая клавиша)
    "ctrl": 0xA2, "control": 0xA2, "lctrl": 0xA2, "rctrl": 0xA3,
    "shift": 0xA0, "lshift": 0xA0, "rshift": 0xA1,
    "alt": 0xA4, "lalt": 0xA4, "ralt": 0xA5, "altgr": 0xA5,
    "win": 0x5B, "lwin": 0x5B, "rwin": 0x5C, "windows": 0x5B,
    "menu": 0x5D, "apps": 0x5D,
    # основные
    "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B,
    "tab": 0x09, "space": 0x20, "backspace": 0x08,
    "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "ins": 0x2D,
    "home": 0x24, "end": 0x23,
    "pageup": 0x21, "page_up": 0x21, "pgup": 0x21,
    "pagedown": 0x22, "page_down": 0x22, "pgdn": 0x22,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "capslock": 0x14, "caps_lock": 0x14,
    "printscreen": 0x2C, "print_screen": 0x2C, "prtsc": 0x2C,
    "pause": 0x13, "numlock": 0x90, "num_lock": 0x90,
    "scrolllock": 0x91, "scroll_lock": 0x91,
    # цифровой блок
    "nummul": 0x6A, "numadd": 0x6B, "numsub": 0x6D, "numdec": 0x6E, "numdiv": 0x6F,
    # медиаклавиши (системные: действуют на «текущий» плеер Windows)
    "volume_mute": 0xAD, "mute": 0xAD,
    "volume_down": 0xAE, "volume_up": 0xAF,
    "next_track": 0xB0, "prev_track": 0xB1, "previous_track": 0xB1,
    "stop_media": 0xB2, "play_pause": 0xB3,
    # знаки (позиции клавиш US-раскладки)
    "minus": 0xBD, "-": 0xBD,
    "equals": 0xBB, "plus": 0xBB, "=": 0xBB,
    "comma": 0xBC, ",": 0xBC,
    "period": 0xBE, "dot": 0xBE, ".": 0xBE,
    "slash": 0xBF, "/": 0xBF,
    "backtick": 0xC0, "grave": 0xC0, "`": 0xC0,
    "lbracket": 0xDB, "[": 0xDB,
    "backslash": 0xDC, "\\": 0xDC,
    "rbracket": 0xDD, "]": 0xDD,
    "semicolon": 0xBA, ";": 0xBA,
    "quote": 0xDE, "'": 0xDE,
}
_NAMED_VKS.update({f"f{n}": 0x70 + n - 1 for n in range(1, 25)})   # f1..f24
_NAMED_VKS.update({f"num{n}": 0x60 + n for n in range(10)})        # num0..num9

# Клавиши, которым нужен флаг «расширенная» (иначе Windows примет их за цифровой блок и т.п.)
_EXTENDED_VKS = {
    0xA3, 0xA5, 0x5B, 0x5C, 0x5D,        # rctrl, ralt, win, apps
    0x2D, 0x2E, 0x24, 0x23, 0x21, 0x22,  # ins, del, home, end, pgup, pgdn
    0x25, 0x26, 0x27, 0x28,              # стрелки
    0x90, 0x6F, 0x2C,                    # numlock, numdiv, printscreen
}


def key_name_to_vk(name: str) -> int:
    norm = name.strip().lower()
    if len(norm) > 1:  # "volume mute" / "volume-mute" -> "volume_mute"; одиночный "-" не трогаем
        norm = norm.replace(" ", "_").replace("-", "_")
    if len(norm) == 1 and ("a" <= norm <= "z" or "0" <= norm <= "9"):
        return ord(norm.upper())
    if norm in _NAMED_VKS:
        return _NAMED_VKS[norm]
    raise ValueError(tr("unknown key {name!r}", name=name.strip()))


def parse_keys(text: str) -> tuple[int, ...]:
    """"ctrl+shift+m" -> (VK_LCONTROL, VK_LSHIFT, VK_M). Ошибка -> ValueError."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError(tr("empty key string"))
    parts = text.split("+")
    if any(not p.strip() for p in parts):
        raise ValueError(tr("extra '+' in {text!r} (write the '+' key itself as 'plus')", text=text))
    return tuple(key_name_to_vk(p) for p in parts)


# --- SendInput ------------------------------------------------------------

_user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
MAPVK_VK_TO_VSC_EX = 4
ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


_user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
_user32.SendInput.restype = wintypes.UINT
_user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
_user32.MapVirtualKeyW.restype = wintypes.UINT


def _key_input(vk: int, up: bool) -> INPUT:
    scan = _user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC_EX)
    flags = KEYEVENTF_KEYUP if up else 0
    if (scan >> 8) in (0xE0, 0xE1) or vk in _EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.ki = KEYBDINPUT(wVk=vk, wScan=scan & 0xFF, dwFlags=flags, time=0, dwExtraInfo=0)
    return inp


def _send(inputs: list[INPUT]) -> None:
    if not inputs:
        return
    array = (INPUT * len(inputs))(*inputs)
    sent = _user32.SendInput(len(inputs), array, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        log.warning("SendInput отправил %d из %d (ошибка %d)", sent, len(inputs), ctypes.get_last_error())


def press(vks: tuple[int, ...]) -> None:
    """Зажать клавиши по порядку (модификаторы первыми)."""
    _send([_key_input(vk, up=False) for vk in vks])


def release(vks: tuple[int, ...]) -> None:
    """Отпустить клавиши в обратном порядке."""
    _send([_key_input(vk, up=True) for vk in reversed(vks)])


def tap(vks: tuple[int, ...]) -> None:
    press(vks)
    release(vks)


# --- печать текста ---------------------------------------------------------

KEYEVENTF_UNICODE = 0x0004
VK_RETURN, VK_TAB = 0x0D, 0x09
# Символ уходит как VK_PACKET, и программа узнаёт букву в момент обработки, а Windows помнит только
# последний отправленный символ. Если отправить текст пачкой, а программа задумается (например, на Enter),
# накопившиеся события превратятся в последнюю букву («кар жизнь» → «ррр ььььь») или потеряются.
# Поэтому печатаем по символу и перед следующим ждём, пока окно обработает предыдущий (_wait_target),
# плюс короткая пауза; после Enter/Tab — подольше.
CHAR_DELAY = 0.005       # с между символами
LINE_DELAY = 0.03        # с после Enter / Tab
CHAR_WAIT_MS = 300       # сколько максимум ждать, пока окно разберёт ввод после символа
LINE_WAIT_MS = 1500      # … после Enter / Tab (программа может отправлять сообщение, перерисовывать)

WM_NULL = 0x0000
SMTO_ABORTIFHUNG = 0x0002
_user32.SendMessageTimeoutW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                        wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t))
_user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t


def _wait_target(timeout_ms: int) -> None:
    """Дождаться, пока активное окно вернётся к разбору своей очереди сообщений.
    SendMessage другому потоку возвращается только когда тот снова вызывает GetMessage — значит,
    предыдущий ввод уже обработан и следующий символ не превратится в чужую букву.
    Зависшее окно (SMTO_ABORTIFHUNG) и таймаут — не ждём дольше, печатаем дальше."""
    hwnd = _user32.GetForegroundWindow()
    if hwnd:
        result = ctypes.c_size_t()
        _user32.SendMessageTimeoutW(hwnd, WM_NULL, 0, 0, SMTO_ABORTIFHUNG, timeout_ms, ctypes.byref(result))


def _unicode_inputs(char: str) -> list[INPUT]:
    """Символ как «набранный» UTF-16-код (KEYEVENTF_UNICODE): не зависит от раскладки,
    работает для кириллицы и эмодзи (суррогатная пара — два кода)."""
    data = char.encode("utf-16-le")
    inputs = []
    for i in range(0, len(data), 2):
        code = int.from_bytes(data[i:i + 2], "little")
        for up in (False, True):
            inp = INPUT(type=INPUT_KEYBOARD)
            inp.ki = KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0),
                                time=0, dwExtraInfo=0)
            inputs.append(inp)
    return inputs


def type_text(text: str) -> None:
    """Напечатать текст как с клавиатуры. Перенос строки — Enter, табуляция — Tab
    (их программы ждут как клавиши, а не как символы). Блокирует на время печати
    (~8 мс на символ) — вызывать из потока макросов, не из окна."""
    for char in text.replace("\r\n", "\n"):
        if char in "\n\t":
            vk = VK_RETURN if char == "\n" else VK_TAB
            _send([_key_input(vk, up=False), _key_input(vk, up=True)])
            time.sleep(LINE_DELAY)
            _wait_target(LINE_WAIT_MS)
        else:
            _send(_unicode_inputs(char))
            time.sleep(CHAR_DELAY)
            _wait_target(CHAR_WAIT_MS)
