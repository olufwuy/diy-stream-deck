"""OBS через obs-websocket v5 (встроен в OBS 28+): стрим, запись, сцены, мьют источников, видимость источника в сцене.

На каждую команду — новое соединение: OBS на этом же компьютере отвечает сразу, а переподключения
и состояние не нужны, пока нет подсветки по статусам.
shortcut: клиент WebSocket свой и минимальный; понадобятся события OBS (подсветка) — взять постоянное соединение.

Проверка без платы (адрес и пароль — из «Интеграций», app/settings.json):
  py app/obs.py                      — связь, сцены, источники звука и источники текущей сцены
  py app/obs.py scene "Игра"         — выполнить команду (stream, record, scene, source_mute, source_visible)
"""

import base64
import hashlib
import json
import logging
import os
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

from i18n import tr

log = logging.getLogger("obs")

COMMANDS = ("stream", "record", "scene", "source_mute", "source_visible")
TARGET_COMMANDS = ("scene", "source_mute", "source_visible")    # им нужно имя сцены / источника
TIMEOUT = 3.0
MAX_MESSAGE = 4 * 1024 * 1024

_TEXT, _CLOSE, _PING, _PONG = 1, 8, 9, 10
_WRONG_PASSWORD = 4009


class ObsError(Exception):
    pass


class _WebSocket:
    def __init__(self, host: str, port: int):
        self._sock = socket.create_connection((host, port), TIMEOUT)
        self._reader = self._sock.makefile("rb")
        try:
            key = base64.b64encode(os.urandom(16)).decode()
            self._sock.sendall(
                (f"GET / HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                 f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
                 f"Sec-WebSocket-Protocol: obswebsocket.json\r\n\r\n").encode())
            if b" 101 " not in self._reader.readline():
                raise ObsError(tr("{host}:{port} is not an obs-websocket server", host=host, port=port))
            while self._reader.readline() not in (b"\r\n", b""):
                pass
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        self._reader.close()      # иначе сокет остаётся открытым, пока жив его файловый объект
        self._sock.close()

    def send(self, payload: bytes, opcode: int = _TEXT) -> None:
        size = len(payload)
        if size < 126:
            head = bytes((0x80 | opcode, 0x80 | size))
        elif size < 65536:
            head = bytes((0x80 | opcode, 0x80 | 126)) + size.to_bytes(2, "big")
        else:
            head = bytes((0x80 | opcode, 0x80 | 127)) + size.to_bytes(8, "big")
        mask = os.urandom(4)      # клиент обязан маскировать данные
        self._sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def _read(self, size: int) -> bytes:
        data = self._reader.read(size)
        if len(data) < size:
            raise ObsError(tr("OBS closed the connection"))
        return data

    def receive(self) -> dict:
        message = b""
        while True:
            first, second = self._read(2)
            size = second & 0x7F
            if size >= 126:
                size = int.from_bytes(self._read(2 if size == 126 else 8), "big")
            if size + len(message) > MAX_MESSAGE:
                raise ObsError(tr("reply is too large"))
            payload = self._read(size)
            opcode = first & 0x0F
            if opcode == _CLOSE:
                if int.from_bytes(payload[:2], "big") == _WRONG_PASSWORD:
                    raise ObsError(tr("wrong OBS password"))
                raise ObsError(f"{tr('OBS closed the connection')} {payload[2:].decode(errors='replace')}".strip())
            if opcode == _PING:
                self.send(payload, _PONG)
            elif opcode != _PONG:
                message += payload
                if first & 0x80:          # последний кусок сообщения
                    return json.loads(message)


def _hash(text: str) -> str:
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


class Obs:
    """Соединение с OBS: with Obs(host, port, password) as obs: obs.request("GetVersion")."""

    def __init__(self, host: str, port: int, password: str = ""):
        self._address = (host, port)
        self._password = password
        self._count = 0

    def __enter__(self) -> "Obs":
        self._ws = _WebSocket(*self._address)
        try:
            hello = self._ws.receive()["d"]
            identify = {"rpcVersion": 1, "eventSubscriptions": 0}
            auth = hello.get("authentication")
            if auth:
                if not self._password:
                    raise ObsError(tr("OBS asks for a password. Enter it in Integrations"))
                identify["authentication"] = _hash(_hash(self._password + auth["salt"]) + auth["challenge"])
            self._send(1, identify)
            if self._ws.receive()["op"] != 2:
                raise ObsError(tr("OBS did not accept the connection"))
        except BaseException:
            self._ws.close()
            raise
        return self

    def __exit__(self, *exc) -> None:
        self._ws.close()

    def _send(self, op: int, data: dict) -> None:
        self._ws.send(json.dumps({"op": op, "d": data}).encode())

    def request(self, kind: str, **data) -> dict:
        self._count += 1
        request_id = str(self._count)
        self._send(6, {"requestType": kind, "requestId": request_id, "requestData": data})
        while True:
            message = self._ws.receive()
            if message["op"] == 7 and message["d"]["requestId"] == request_id:
                break
        status = message["d"]["requestStatus"]
        if not status["result"]:
            raise ObsError(status.get("comment") or tr("{kind}: error {code}", kind=kind, code=status.get("code")))
        return message["d"].get("responseData") or {}


def scene_names(obs: Obs) -> list[str]:
    # OBS отдаёт сцены снизу вверх — переворачиваем в порядок списка в самой программе
    return [s["sceneName"] for s in reversed(obs.request("GetSceneList")["scenes"])]


def scene_sources(obs: Obs) -> list[str]:
    """Источники текущей программной сцены сверху вниз (OBS отдаёт снизу вверх)."""
    scene = obs.request("GetCurrentProgramScene")["currentProgramSceneName"]
    return [i["sourceName"] for i in reversed(obs.request("GetSceneItemList", sceneName=scene)["sceneItems"])]


def audio_inputs(obs: Obs) -> list[str]:
    """Источники, у которых есть звук (у остальных OBS на вопрос о мьюте отвечает ошибкой)."""
    result = []
    for item in obs.request("GetInputList")["inputs"]:
        try:
            obs.request("GetInputMute", inputName=item["inputName"])
        except ObsError:
            continue
        result.append(item["inputName"])
    return result


def run_command(obs: Obs, command: str, target: str = "") -> str:
    """Выполнить команду кнопки. Вернуть, что получилось, — для лога и уведомления."""
    if command in ("stream", "record"):
        active = obs.request("ToggleStream" if command == "stream" else "ToggleRecord").get("outputActive")
        name = tr("Stream") if command == "stream" else tr("Recording")
        if active is None:
            return tr("{name}: toggled", name=name)
        if command == "stream":
            return tr("Stream started") if active else tr("Stream stopped")
        return tr("Recording started") if active else tr("Recording stopped")
    if command == "scene":
        obs.request("SetCurrentProgramScene", sceneName=target)
        return tr("Scene \"{target}\"", target=target)
    if command == "source_mute":
        muted = obs.request("ToggleInputMute", inputName=target)["inputMuted"]
        return tr("{target}: sound muted", target=target) if muted else tr("{target}: sound on", target=target)
    if command == "source_visible":
        # shortcut: источники внутри групп не ищем (GetSceneItemId смотрит только верхний уровень сцены)
        scene = obs.request("GetCurrentProgramScene")["currentProgramSceneName"]
        try:
            item = obs.request("GetSceneItemId", sceneName=scene, sourceName=target)["sceneItemId"]
        except ObsError:
            raise ObsError(tr("\"{target}\" is not in the current scene \"{scene}\"", target=target, scene=scene)) from None
        enabled = obs.request("GetSceneItemEnabled", sceneName=scene, sceneItemId=item)["sceneItemEnabled"]
        obs.request("SetSceneItemEnabled", sceneName=scene, sceneItemId=item, sceneItemEnabled=not enabled)
        return tr("{target}: hidden", target=target) if enabled else tr("{target}: shown", target=target)
    raise ValueError(tr("unknown command {command!r}", command=command))


def _problem(exc: Exception) -> str:
    if isinstance(exc, ObsError):
        return str(exc)
    if isinstance(exc, OSError):
        return tr("OBS is not responding. Is it running, and is the WebSocket server enabled?")
    return tr("unexpected reply from OBS ({error})", error=f"{type(exc).__name__}: {exc}")


class ObsController:
    """Свой поток: ни порт, ни окно не ждут OBS."""

    def __init__(self, connection: Callable[[], tuple[str, int, str]]):
        """connection() → (адрес, порт, пароль) — читается заново перед каждой командой."""
        self._connection = connection
        self.on_notify: Optional[Callable[[str, str], None]] = None   # из потока OBS: заголовок, текст
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="OBS")

    def stop(self) -> None:
        self._pool.shutdown(wait=True, cancel_futures=True)

    def _open(self) -> Obs:
        return Obs(*self._connection())

    def command(self, command: str, target: str = "") -> None:
        def job() -> None:
            try:
                with self._open() as obs:
                    result = run_command(obs, command, target)
            except Exception as exc:
                log.warning("OBS: %s %s: %s", command, target, _problem(exc))
                self._notify(tr("OBS: failed"), _problem(exc))
                return
            log.info("OBS: %s", result)
            if command != "scene":       # смену сцены и так видно
                self._notify(result, "OBS")

        self._pool.submit(job)

    def request_names(self, command: str, callback: Callable[[Optional[list[str]]], None]) -> None:
        """Сцены ("scene"), источники текущей сцены ("source_visible") или источники звука. callback — из потока OBS; None — не получилось."""
        def job() -> None:
            try:
                with self._open() as obs:
                    result = (scene_names if command == "scene" else
                              scene_sources if command == "source_visible" else audio_inputs)(obs)
            except Exception as exc:
                log.warning("OBS: список не получен: %s", _problem(exc))
                result = None
            callback(result)

        self._pool.submit(job)

    def check(self, callback: Callable[[bool, str], None]) -> None:
        """«Проверить связь»: callback(успех, что показать) — из потока OBS."""
        def job() -> None:
            try:
                with self._open() as obs:
                    version = obs.request("GetVersion")["obsVersion"]
                    text = tr("Connected: OBS {version}, scenes: {count}", version=version, count=len(scene_names(obs)))
            except Exception as exc:
                callback(False, _problem(exc))
            else:
                callback(True, text)

        self._pool.submit(job)

    def _notify(self, title: str, message: str) -> None:
        if self.on_notify:
            self.on_notify(title, message)


def _cli(args: list[str]) -> None:
    from settings import Settings
    settings = Settings()
    with Obs(settings.get("obs_host"), settings.get("obs_port"), settings.get("obs_password")) as obs:
        if args:
            print(run_command(obs, *args))
            return
        print("Связь есть: OBS", obs.request("GetVersion")["obsVersion"])
        print("Сцены:", ", ".join(scene_names(obs)) or "нет")
        print("Источники звука:", ", ".join(audio_inputs(obs)) or "нет")
        print("Источники сцены:", ", ".join(scene_sources(obs)) or "нет")


if __name__ == "__main__":
    argv = sys.argv[1:]
    if argv and not (argv[0] in COMMANDS and len(argv) == 1 + (argv[0] in TARGET_COMMANDS)):
        print(__doc__)
        sys.exit(1)
    try:
        _cli(argv)
    except Exception as exc:
        print("Ошибка:", _problem(exc))
        sys.exit(1)
