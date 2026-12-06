"""Запуск программ и открытие ссылок / папок / файлов (действия launch и open). Без Qt."""

import ctypes
import logging
import os
import threading
import time
from ctypes import wintypes
from typing import Callable, Optional

import keys
from i18n import tr

log = logging.getLogger("launcher")

SW_SHOWNORMAL = 1
SW_RESTORE = 9
VK_UNASSIGNED = 0xE8          # клавиша, которую приложения не используют
ASFW_ANY = -1
EXPLORER_CLASS = "CabinetWClass"
FOLDER_WAIT = 1.0
FOLDER_POLL = 0.1
SEE_MASK_NOASYNC = 0x100
SEE_MASK_FLAG_NO_UI = 0x400
COINIT_APARTMENTTHREADED = 0x2
COINIT_DISABLE_OLE1DDE = 0x4


def _reason(code: int) -> str:
    """Расшифровка кода ShellExecute (tr() при показе, не при импорте)."""
    if code == 2:
        return tr("file not found")
    if code == 3:
        return tr("path not found")
    if code == 5:
        return tr("access denied")
    if code == 8:
        return tr("not enough memory")
    if code == 26:
        return tr("sharing violation")
    if code == 27:
        return tr("incomplete or invalid file association")
    if code == 28:
        return tr("timed out")
    if code in (31, 1155):
        return tr("no program to open it with")
    if code == 32:
        return tr("library (DLL) not found")
    return tr("error code {code}", code=code)


class _ShellExecuteInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
                ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]


_shell32 = _ole32 = None


def _libs():
    global _shell32, _ole32
    if _shell32 is None:
        _shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        _shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(_ShellExecuteInfo)]
        _shell32.ShellExecuteExW.restype = wintypes.BOOL
        _ole32 = ctypes.WinDLL("ole32")
        _ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        _ole32.CoInitializeEx.restype = ctypes.c_long
        _ole32.CoUninitialize.argtypes = []
        _ole32.CoUninitialize.restype = None
    return _shell32, _ole32


def _shell_execute(verb: str, file: str, params: Optional[str], directory: Optional[str]) -> int:
    """Вызов ShellExecuteExW без системных окон ошибок. 0 — успех, иначе код ошибки Windows."""
    shell32, _ = _libs()
    info = _ShellExecuteInfo()
    info.cbSize = ctypes.sizeof(_ShellExecuteInfo)
    info.fMask = SEE_MASK_NOASYNC | SEE_MASK_FLAG_NO_UI
    info.lpVerb, info.lpFile, info.lpParameters, info.lpDirectory = verb, file, params, directory
    info.nShow = SW_SHOWNORMAL
    if shell32.ShellExecuteExW(ctypes.byref(info)):
        return 0
    return ctypes.get_last_error() or 31


# --- окна: вывести уже открытый Проводник вперёд ---------------------------

_user32 = None


def _u32():
    global _user32
    if _user32 is None:
        u = ctypes.WinDLL("user32", use_last_error=True)
        wnd_enum = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        u.EnumWindows.argtypes = [wnd_enum, wintypes.LPARAM]
        u.EnumWindows.restype = wintypes.BOOL
        u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetClassNameW.restype = ctypes.c_int
        u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetWindowTextW.restype = ctypes.c_int
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.IsWindowVisible.restype = wintypes.BOOL
        u.IsIconic.argtypes = [wintypes.HWND]
        u.IsIconic.restype = wintypes.BOOL
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u.ShowWindow.restype = wintypes.BOOL
        u.SetForegroundWindow.argtypes = [wintypes.HWND]
        u.SetForegroundWindow.restype = wintypes.BOOL
        u.GetForegroundWindow.argtypes = []
        u.GetForegroundWindow.restype = wintypes.HWND
        u.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]
        u.AllowSetForegroundWindow.restype = wintypes.BOOL
        u.wnd_enum = wnd_enum
        _user32 = u
    return _user32


def allow_foreground() -> None:
    """Разрешить смену фокуса: фоновый процесс получает на это право после последнего ввода,
    поэтому шлём нажатие неназначенной клавиши, затем AllowSetForegroundWindow(ASFW_ANY)."""
    try:
        keys.tap((VK_UNASSIGNED,))
        _u32().AllowSetForegroundWindow(ASFW_ANY & 0xFFFFFFFF)
    except Exception:
        log.exception("не удалось разблокировать фокус")


TAB_SUFFIXES = (" и ещё ", " and ")       # «Загрузки и ещё 2 вкладки», «Downloads and 2 more tabs»
APP_SEPARATORS = (" - ", " — ")           # перед именем программы в конце заголовка


def find_folder_window(windows, path: str) -> Optional[int]:
    """Окно Проводника папки среди [(hwnd, класс, заголовок)]: класс CabinetWClass, заголовок
    без учёта регистра равен имени папки или полному пути. Нет такого — None."""
    full = os.path.normpath(path).rstrip("\\/")
    name = os.path.basename(full)
    wanted = {full.casefold()}
    if name:
        wanted.add(name.casefold())
    else:                                   # корень диска: «C:» — показываем как «C:\»
        wanted.add((full + "\\").casefold())
    explorers = []
    for hwnd, cls, title in windows:
        if cls != EXPLORER_CLASS:
            continue
        title = title.strip().casefold()
        explorers.append((hwnd, title))
        for sep in APP_SEPARATORS:          # Windows 11: «app - File Explorer» / «app — Проводник»
            if sep in title:
                explorers.append((hwnd, title.rsplit(sep, 1)[0]))
    for hwnd, title in explorers:
        if title in wanted:
            return hwnd
    # Проводник с вкладками (Windows 11): «<папка> и ещё 2 вкладки — Проводник» — активная вкладка первой
    for hwnd, title in explorers:
        if any(title.startswith(w + sep) for w in wanted for sep in TAB_SUFFIXES):
            return hwnd
    return None


def _list_windows() -> list:
    u = _u32()
    found = []

    def cb(hwnd, _):
        if u.IsWindowVisible(hwnd):
            cls, title = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(512)
            u.GetClassNameW(hwnd, cls, 256)
            u.GetWindowTextW(hwnd, title, 512)
            found.append((hwnd, cls.value, title.value))
        return True

    u.EnumWindows(u.wnd_enum(cb), 0)
    return found


def _raise(hwnd: int) -> None:
    """Вывести окно вперёд: свёрнутое восстановить, при отказе Windows — повтор с разблокировкой ввода."""
    u = _u32()
    if u.GetForegroundWindow() == hwnd:
        return
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, SW_RESTORE)
    if not u.SetForegroundWindow(hwnd) and u.GetForegroundWindow() != hwnd:
        allow_foreground()
        u.SetForegroundWindow(hwnd)


def raise_folder_window(path: str) -> None:
    """Подождать (до ~1 с) окно папки и вывести вперёд, если оно не активно. Нет окна — ничего."""
    deadline = time.monotonic() + FOLDER_WAIT
    while True:
        time.sleep(FOLDER_POLL)
        hwnd = find_folder_window(list_windows(), path)
        if hwnd is not None or time.monotonic() >= deadline:
            break
    if hwnd is not None:
        _raise(hwnd)


# Точка подмены списка окон в самопроверке.
list_windows: Callable[[], list] = _list_windows


# Точка подмены в самопроверке (чтобы не запускать настоящие программы). Возвращает 0 или код ошибки.
shell_execute: Callable[[str, str, Optional[str], Optional[str]], int] = _shell_execute


def expand(value: str) -> str:
    """Раскрыть %VAR% в пути / адресе."""
    return os.path.expandvars(value)


def _clean(value: str) -> str:
    """Раскрыть переменные и убрать пробелы и кавычки («Копировать как путь» даёт путь в кавычках)."""
    return expand(value).strip().strip('"').strip()


def error_text(code: int, target: str, what: str = "launch") -> str:
    """what: "launch" или "open"."""
    if what == "open":
        return tr("Could not open: {target} ({reason})", target=target, reason=_reason(code))
    return tr("Could not launch: {target} ({reason})", target=target, reason=_reason(code))


def _work_dir(path: str) -> Optional[str]:
    directory = os.path.dirname(path)
    return directory if directory and os.path.isdir(directory) else None


def launch(path: str, args: str = "") -> Optional[str]:
    """Запустить файл. None — успех, иначе текст ошибки."""
    path = _clean(path)
    allow_foreground()
    code = shell_execute("open", path, expand(args) if args else None, _work_dir(path))
    if code == 0:
        return None
    return error_text(code, path)


def open_target(target: str) -> Optional[str]:
    """Открыть ссылку / папку / файл программой по умолчанию. None — успех, иначе текст ошибки."""
    target = _clean(target)
    if os.path.isdir(target):
        return _open_folder(target)
    allow_foreground()
    code = shell_execute("open", target, None, None)
    return None if code == 0 else error_text(code, target, "open")


def _open_folder(target: str) -> Optional[str]:
    """Папка уже активной вкладкой — просто вывести окно; иначе открыть в новом окне
    (глагол «opennewwindow»; не вышло — обычный «open»), чтобы нужная папка была видна."""
    try:
        hwnd = find_folder_window(list_windows(), target)
    except Exception:
        log.exception("не удалось получить список окон")
        hwnd = None
    if hwnd is not None:
        allow_foreground()
        _raise(hwnd)
        return None
    allow_foreground()
    code = shell_execute("opennewwindow", target, None, None)
    if code != 0:
        code = shell_execute("open", target, None, None)
    if code != 0:
        return error_text(code, target, "open")
    try:
        raise_folder_window(target)
    except Exception:
        log.exception("не удалось вывести окно папки вперёд")
    return None


def run_async(kind: str, value: str, args: str = "",
              notify: Optional[Callable[[str, str], None]] = None) -> threading.Thread:
    """Выполнить launch / open в отдельном демон-потоке, не задерживая порт.
    Ошибку пишем в лог и показываем через notify(заголовок, текст)."""
    def job():
        com = False
        try:
            com = _libs()[1].CoInitializeEx(None, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE) >= 0
        except Exception:
            log.exception("CoInitializeEx не удался")
        try:
            _work()
        finally:
            if com:
                _libs()[1].CoUninitialize()

    def _work():
        try:
            if not value.strip():
                error = (tr("No program path specified") if kind == "launch"
                         else tr("No link or folder specified"))
            else:
                error = launch(value, args) if kind == "launch" else open_target(value)
        except Exception as exc:
            log.exception("%s %s: сбой", kind, value)
            error = error_text(-1, value) + f": {exc}"
        if error:
            log.error(error)
            if notify:
                try:
                    notify(tr("Button failed"), error)
                except Exception:
                    log.exception("уведомление не показано")
        else:
            log.info("%s: %s — выполнено", kind, value)

    thread = threading.Thread(target=job, name="Launcher", daemon=True)
    thread.start()
    return thread
