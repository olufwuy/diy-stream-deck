"""Управление плеерами через медиасессии Windows (GSMTC).

У каждого приложения своя сессия, поэтому можно поставить на паузу именно Spotify,
даже если параллельно играет YouTube в браузере.

Проверка без платы:
  py app/media.py                       — показать текущие сессии (имена для "app" в конфиге)
  py app/media.py Spotify play_pause    — выполнить команду
"""

import asyncio
import logging
import sys
import threading
from dataclasses import dataclass
from typing import Callable, Optional

import startup_check
from i18n import tr
from paths import FROZEN

try:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as SessionManager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
    )
    HAVE_WINRT = True
except ImportError:         # winrt необязателен: без него не работают только медиа-кнопки
    SessionManager = PlaybackStatus = None
    HAVE_WINRT = False

log = logging.getLogger("media")


def no_winrt_text() -> str:
    return tr("Media buttons don't work: the winrt library is missing. Reinstall the program") if FROZEN \
        else tr("Media buttons don't work: the winrt library is missing. Run setup.bat")


NOTIFY_INTERVAL = 60.0      # не чаще раза в минуту

COMMANDS = ("play_pause", "play", "pause", "next", "prev")


@dataclass
class SessionInfo:
    app: str        # source_app_user_model_id, например "Spotify.exe"
    status: str     # playing / paused / ...
    title: str
    artist: str


def _status_name(session) -> str:
    try:
        return PlaybackStatus(session.get_playback_info().playback_status).name.lower()
    except Exception:
        return "?"


def _is_playing(session) -> bool:
    try:
        return session.get_playback_info().playback_status == PlaybackStatus.PLAYING
    except Exception:
        return False


async def _get_manager() -> SessionManager:
    return await SessionManager.request_async()


async def list_sessions(manager: SessionManager) -> list[SessionInfo]:
    result = []
    for session in manager.get_sessions():
        title = artist = ""
        try:
            props = await session.try_get_media_properties_async()
            title, artist = props.title or "", props.artist or ""
        except Exception:
            pass
        result.append(SessionInfo(session.source_app_user_model_id, _status_name(session), title, artist))
    return result


async def run_command(manager: SessionManager, app: str, command: str) -> str:
    """Выполнить команду в сессиях, у которых app встречается в имени. Вернуть текст для лога."""
    needle = app.lower()
    all_sessions = list(manager.get_sessions())
    matched = [s for s in all_sessions if needle in s.source_app_user_model_id.lower()]
    if not matched:
        available = ", ".join(s.source_app_user_model_id for s in all_sessions) or "нет ни одной"
        raise LookupError(f"нет медиасессии {app!r} (сейчас есть: {available})")

    # У приложения может быть несколько сессий (например, несколько вкладок браузера).
    playing = [s for s in matched if _is_playing(s)]
    if command == "play_pause":
        # Что-то играет — ставим на паузу всё играющее; иначе запускаем одну.
        targets, method = (playing, "try_pause_async") if playing else (matched[:1], "try_play_async")
    elif command == "pause":
        targets, method = playing, "try_pause_async"
    elif command == "play":
        targets, method = matched[:1], "try_play_async"
    elif command in ("next", "prev"):
        targets = (playing or matched)[:1]
        method = "try_skip_next_async" if command == "next" else "try_skip_previous_async"
    else:
        raise ValueError(f"неизвестная команда {command!r}")

    if not targets:
        return f"{app}: нечего ставить на паузу — ничего не играет"
    done = []
    for session in targets:
        ok = await getattr(session, method)()
        done.append(f"{session.source_app_user_model_id}: {method.removeprefix('try_').removesuffix('_async')}"
                    f"{'' if ok else ' (приложение отказалось)'}")
    return "; ".join(done)


class MediaController:
    """Отдельный поток с asyncio: GSMTC асинхронный, а события кнопок приходят из потока порта."""

    def __init__(self):
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name="Media", daemon=True)
        self._manager: Optional[SessionManager] = None
        self.on_notify: Optional[Callable[[str, str], None]] = None   # заголовок, текст
        self._notify_limit = startup_check.RateLimiter(NOTIFY_INTERVAL)

    def _no_winrt(self) -> None:
        log.warning(no_winrt_text())
        if self.on_notify and self._notify_limit.allow():
            self.on_notify(tr("Media"), no_winrt_text())

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=2)

    def command(self, app: str, command: str) -> None:
        """Отправить команду и сразу вернуться (поток порта не ждёт плеер)."""
        if not HAVE_WINRT:
            self._no_winrt()
            return
        future = asyncio.run_coroutine_threadsafe(self._command(app, command), self._loop)
        future.add_done_callback(self._log_result)

    def request_sessions(self, callback: Callable[[Optional[list[SessionInfo]]], None]) -> None:
        """Список текущих медиасессий (для GUI). callback вызывается из потока медиа; None — ошибка."""
        if not HAVE_WINRT:
            callback(None)
            return

        def done(future) -> None:
            try:
                result = future.result()
            except Exception:
                log.exception("Медиа: не удалось получить список сессий")
                result = None
            callback(result)

        asyncio.run_coroutine_threadsafe(self._sessions(), self._loop).add_done_callback(done)

    async def _sessions(self) -> list[SessionInfo]:
        if self._manager is None:
            self._manager = await _get_manager()
        return await list_sessions(self._manager)

    async def _command(self, app: str, command: str) -> str:
        if self._manager is None:
            self._manager = await _get_manager()
        return await run_command(self._manager, app, command)

    @staticmethod
    def _log_result(future) -> None:
        try:
            log.info("Медиа: %s", future.result())
        except LookupError as exc:
            log.warning("Медиа: %s", exc)
        except Exception:
            log.exception("Медиа: ошибка")


async def _cli(args: list[str]) -> None:
    manager = await _get_manager()
    if len(args) == 2:
        print(await run_command(manager, args[0], args[1]))
        return
    sessions = await list_sessions(manager)
    if not sessions:
        print("Медиасессий нет. Включи музыку или видео и запусти ещё раз.")
        return
    print("Медиасессии (в конфиг в \"app\" пиши часть имени из первой колонки):\n")
    for s in sessions:
        track = " — ".join(x for x in (s.artist, s.title) if x)
        print(f"  {s.app:45} {s.status:8} {track}")


if __name__ == "__main__":
    if not HAVE_WINRT:
        print(no_winrt_text())
        sys.exit(1)
    if len(sys.argv) not in (1, 3) or (len(sys.argv) == 3 and sys.argv[2] not in COMMANDS):
        print(__doc__)
        print("Команды:", ", ".join(COMMANDS))
        sys.exit(1)
    try:
        asyncio.run(_cli(sys.argv[1:]))
    except LookupError as exc:
        print("Ошибка:", exc)
        sys.exit(1)
