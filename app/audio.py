"""Звук через Windows Core Audio: мьют микрофона, громкость и мьют отдельных приложений.

Микрофон — устройство записи по умолчанию (и «обычное», и «для связи», если они разные).
Приложение ищется по части имени его exe среди аудиосессий всех активных устройств вывода — тех же,
что показывает микшер громкости. Пока программа ни разу не издавала звук, сессии у неё нет.

COM вызывается прямо через ctypes (как WinAPI в keys.py) — без лишних библиотек.

Проверка без платы:
  py app/audio.py                      — состояние микрофона и приложения со звуком
  py app/audio.py mic_mute             — выключить / включить микрофон
  py app/audio.py app_mute chrome      — мьют приложения (повторно — снять)
  py app/audio.py volume_down spotify  — громкость приложения на шаг (volume_up — вверх)
"""

import ctypes
import logging
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import PureWindowsPath
from typing import Callable, Iterator, Optional

log = logging.getLogger("audio")

COMMANDS = ("mic_mute", "app_mute", "volume_up", "volume_down")
DEFAULT_STEP = 5         # на сколько процентов меняется громкость за нажатие

_ole32 = ctypes.OleDLL("ole32")
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_kernel32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                 ctypes.POINTER(wintypes.DWORD))
_kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)


class _GUID(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_ubyte * 16)]

    def __init__(self, text: str):
        super().__init__()
        self.bytes[:] = uuid.UUID(text).bytes_le


_CLSID_ENUMERATOR = _GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")
_IID_ENUMERATOR = _GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")
_IID_ENDPOINT_VOLUME = _GUID("5CDF2C82-841E-4546-9722-0CF74078229A")
_IID_SESSION_MANAGER2 = _GUID("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F")
_IID_SESSION_CONTROL2 = _GUID("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D")
_IID_SIMPLE_VOLUME = _GUID("87CE5498-68D6-44E5-9215-6DA47EF883D8")

_CLSCTX_ALL = 23
_RENDER, _CAPTURE = 0, 1                 # EDataFlow
_ROLE_CONSOLE, _ROLE_COMMUNICATIONS = 0, 2
_STATE_ACTIVE = 1
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

_PTR = ctypes.c_void_p
_OUT = ctypes.POINTER(ctypes.c_void_p)
_GUIDP = ctypes.POINTER(_GUID)


class _Com:
    """Указатель на COM-интерфейс: вызов метода по номеру в таблице виртуальных функций."""

    def __init__(self, ptr: ctypes.c_void_p):
        self.ptr = ptr

    def call(self, index: int, argtypes: tuple, *args) -> None:
        """Ошибку (HRESULT) ctypes сам превращает в OSError."""
        vtable = ctypes.cast(self.ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.HRESULT, _PTR, *argtypes)(vtable[index])(self.ptr, *args)

    def release(self) -> None:
        vtable = ctypes.cast(self.ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(wintypes.ULONG, _PTR)(vtable[2])(self.ptr)

    def get(self, ctype, index: int):
        """Метод с одним выходным параметром простого типа."""
        value = ctype()
        self.call(index, (ctypes.POINTER(ctype),), ctypes.byref(value))
        return value.value


@contextmanager
def _out(obj: _Com, index: int, argtypes: tuple = (), *args) -> Iterator[_Com]:
    """Метод, последний параметр которого — новый интерфейс. После блока он освобождается."""
    result = ctypes.c_void_p()
    obj.call(index, (*argtypes, _OUT), *args, ctypes.byref(result))
    com = _Com(result)
    try:
        yield com
    finally:
        com.release()


def _query(obj: _Com, iid: _GUID):
    return _out(obj, 0, (_GUIDP,), ctypes.byref(iid))


def _activate(device: _Com, iid: _GUID):
    return _out(device, 3, (_GUIDP, wintypes.DWORD, _PTR), ctypes.byref(iid), _CLSCTX_ALL, None)


def init_com() -> None:
    """Вызвать один раз в каждом потоке, который работает со звуком."""
    _ole32.CoInitializeEx(None, 0)       # 0 — многопоточный апартамент


@contextmanager
def _enumerator() -> Iterator[_Com]:
    result = ctypes.c_void_p()
    _ole32.CoCreateInstance(ctypes.byref(_CLSID_ENUMERATOR), None, _CLSCTX_ALL,
                            ctypes.byref(_IID_ENUMERATOR), ctypes.byref(result))
    com = _Com(result)
    try:
        yield com
    finally:
        com.release()


# --- микрофон ----------------------------------------------------------------

@contextmanager
def _microphones() -> Iterator[list[_Com]]:
    """Регуляторы громкости микрофонов по умолчанию; первый — «обычный»."""
    contexts, volumes = [], []

    def enter(context):
        value = context.__enter__()
        contexts.append(context)
        return value

    try:
        devices = enter(_enumerator())
        for role in (_ROLE_CONSOLE, _ROLE_COMMUNICATIONS):
            try:
                device = enter(_out(devices, 4, (ctypes.c_int, ctypes.c_int), _CAPTURE, role))
                volumes.append(enter(_activate(device, _IID_ENDPOINT_VOLUME)))
            except OSError:
                continue
        if not volumes:
            raise LookupError("микрофон не найден")
        yield volumes
    finally:
        for context in reversed(contexts):
            context.__exit__(None, None, None)


def mic_muted() -> bool:
    with _microphones() as volumes:
        return bool(volumes[0].get(wintypes.BOOL, 15))


def toggle_mic() -> bool:
    """Выключить / включить микрофон. Вернуть новое состояние: True — выключен."""
    with _microphones() as volumes:
        muted = not volumes[0].get(wintypes.BOOL, 15)
        for volume in volumes:
            volume.call(14, (wintypes.BOOL, _PTR), muted, None)
    return muted


# --- приложения --------------------------------------------------------------

@dataclass
class AppSession:
    app: str             # имя exe без расширения, например "chrome"
    volume: _Com         # ISimpleAudioVolume

    @property
    def level(self) -> int:
        return round(self.volume.get(ctypes.c_float, 4) * 100)

    @property
    def muted(self) -> bool:
        return bool(self.volume.get(wintypes.BOOL, 6))


def _process_name(pid: int) -> str:
    handle = _kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buffer))
        if not _kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return ""
        return PureWindowsPath(buffer.value).stem
    finally:
        _kernel32.CloseHandle(handle)


@contextmanager
def _sessions() -> Iterator[list[AppSession]]:
    """Аудиосессии программ на всех активных устройствах вывода."""
    contexts, found = [], []

    def enter(context):
        value = context.__enter__()
        contexts.append(context)
        return value

    try:
        devices = enter(_enumerator())
        collection = enter(_out(devices, 3, (ctypes.c_int, wintypes.DWORD), _RENDER, _STATE_ACTIVE))
        for i in range(collection.get(wintypes.UINT, 3)):
            try:
                device = enter(_out(collection, 4, (wintypes.UINT,), i))
                manager = enter(_activate(device, _IID_SESSION_MANAGER2))
                sessions = enter(_out(manager, 5))
                count = sessions.get(ctypes.c_int, 3)
            except OSError as exc:       # устройство только что отключили
                log.debug("Звук: устройство пропущено: %s", exc)
                continue
            for j in range(count):
                try:
                    control = enter(_out(sessions, 4, (ctypes.c_int,), j))
                    control2 = enter(_query(control, _IID_SESSION_CONTROL2))
                    pid = control2.get(wintypes.DWORD, 14)
                    name = _process_name(pid) if pid else ""    # pid 0 — системные звуки
                    if name:
                        found.append(AppSession(name, enter(_query(control, _IID_SIMPLE_VOLUME))))
                except OSError as exc:   # программа закрылась, пока перебирали
                    log.debug("Звук: сессия пропущена: %s", exc)
        yield found
    finally:
        for context in reversed(contexts):
            context.__exit__(None, None, None)


def app_names() -> list[str]:
    """Программы, у которых сейчас есть звуковая сессия (без повторов, по алфавиту)."""
    with _sessions() as sessions:
        names = {s.app.lower(): s.app for s in sessions}
    return [names[key] for key in sorted(names)]


def run_app_command(app: str, command: str, step: int = DEFAULT_STEP) -> str:
    """app_mute / volume_up / volume_down для всех сессий, у которых app встречается в имени.
    Вернуть текст для лога."""
    needle = app.lower().removesuffix(".exe")
    with _sessions() as sessions:
        matched = [s for s in sessions if needle in s.app.lower()]
        if not matched:
            available = ", ".join(sorted({s.app for s in sessions})) or "нет ни одной"
            raise LookupError(f"нет звука от программы {app!r} (сейчас есть: {available})")
        if command == "app_mute":
            # Хоть одна звучит — глушим все; все заглушены — включаем.
            mute = any(not s.muted for s in matched)
            for s in matched:
                s.volume.call(5, (wintypes.BOOL, _PTR), mute, None)
            return f"{app}: звук {'выключен' if mute else 'включён'}"
        if command not in ("volume_up", "volume_down"):
            raise ValueError(f"неизвестная команда {command!r}")
        delta = step if command == "volume_up" else -step
        for s in matched:
            level = max(0, min(100, s.level + delta))
            s.volume.call(3, (ctypes.c_float, _PTR), level / 100, None)
            if command == "volume_up" and s.muted:     # прибавляют громкость — значит, хотят слышать
                s.volume.call(5, (wintypes.BOOL, _PTR), False, None)
        return f"{app}: громкость {matched[0].level}%"


class AudioController:
    """Отдельный поток для звука: поток порта не ждёт Windows, а COM настраивается один раз."""

    def __init__(self):
        self.on_mic: Optional[Callable[[bool], None]] = None   # из потока звука после мьюта микрофона
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="Audio", initializer=init_com)

    def stop(self) -> None:
        self._pool.shutdown(wait=True, cancel_futures=True)

    def command(self, command: str, app: str = "", step: int = DEFAULT_STEP) -> None:
        """Выполнить и сразу вернуться."""
        self._pool.submit(self._command, command, app, step)

    def request_apps(self, callback: Callable[[Optional[list[str]]], None]) -> None:
        """Список программ со звуком (для GUI). callback вызывается из потока звука; None — ошибка."""
        def job() -> None:
            try:
                result = app_names()
            except Exception:
                log.exception("Звук: не удалось получить список программ")
                result = None
            callback(result)

        self._pool.submit(job)

    def _command(self, command: str, app: str, step: int) -> None:
        try:
            if command == "mic_mute":
                muted = toggle_mic()
                log.info("Звук: микрофон %s", "выключен" if muted else "включён")
                if self.on_mic:
                    self.on_mic(muted)
            else:
                log.info("Звук: %s", run_app_command(app, command, step))
        except LookupError as exc:
            log.warning("Звук: %s", exc)
        except Exception:
            log.exception("Звук: ошибка")


def _cli(args: list[str]) -> None:
    init_com()
    if args == ["mic_mute"]:
        print("Микрофон", "выключен" if toggle_mic() else "включён")
        return
    if args:
        print(run_app_command(args[1], args[0]))
        return
    try:
        print("Микрофон:", "выключен" if mic_muted() else "включён")
    except LookupError as exc:
        print("Микрофон:", exc)
    with _sessions() as sessions:
        if not sessions:
            print("Программ со звуком нет. Включи музыку или видео и запусти ещё раз.")
            return
        print("\nПрограммы со звуком (в конфиг в \"app\" пиши часть имени из первой колонки):\n")
        for s in sessions:
            print(f"  {s.app:30} {s.level:3}%{'  без звука' if s.muted else ''}")


if __name__ == "__main__":
    argv = sys.argv[1:]
    if not (argv in ([], ["mic_mute"]) or (len(argv) == 2 and argv[0] in COMMANDS[1:])):
        print(__doc__)
        sys.exit(1)
    try:
        _cli(argv)
    except LookupError as exc:
        print("Ошибка:", exc)
        sys.exit(1)
