"""Самопроверка клиента OBS и двойного нажатия без OBS и платы: py app/test_obs.py"""

import json
import socket
import threading

import i18n
import obs
from actions import ActionRunner
from config import Config, ObsAction

i18n.set_language("ru")      # тексты сверяются по-русски

PASSWORD, SALT, CHALLENGE = "secret", "salt", "challenge"
LONG_NAME = "Игра " * 40          # длиннее 125 байт — проверяет длинные кадры


def _frame(payload: bytes, opcode: int = 1, final: bool = True) -> bytes:
    size = len(payload)
    length = bytes((size,)) if size < 126 else bytes((126,)) + size.to_bytes(2, "big")
    return bytes(((0x80 if final else 0) | opcode,)) + length + payload


def _read_frame(reader) -> tuple[int, bytes]:
    first, second = reader.read(2)
    size = second & 0x7F
    if size >= 126:
        size = int.from_bytes(reader.read(2 if size == 126 else 8), "big")
    mask = reader.read(4)
    return first & 0x0F, bytes(b ^ mask[i % 4] for i, b in enumerate(reader.read(size)))


def _fake_obs(server: socket.socket) -> None:
    while True:
        try:
            conn, _ = server.accept()
        except OSError:
            return
        with conn, conn.makefile("rb") as reader:
            while reader.readline() != b"\r\n":
                pass
            conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\n\r\n")

            def send(op, data):
                conn.sendall(_frame(json.dumps({"op": op, "d": data}).encode()))

            send(0, {"authentication": {"salt": SALT, "challenge": CHALLENGE}})
            try:
                identify = json.loads(_read_frame(reader)[1])["d"]
            except (ValueError, OSError):      # клиент без пароля отключается, не представившись
                continue
            if identify["authentication"] != obs._hash(obs._hash(PASSWORD + SALT) + CHALLENGE):
                conn.sendall(_frame((4009).to_bytes(2, "big"), opcode=8))
                continue
            send(2, {})
            while True:
                try:
                    opcode, payload = _read_frame(reader)
                except (ValueError, OSError):
                    break
                if opcode != 1:
                    continue
                request = json.loads(payload)["d"]
                ok = request["requestData"].get("sceneName") != "нет такой"
                response = json.dumps({"op": 7, "d": {
                    "requestId": request["requestId"], "requestStatus": {"result": ok, "comment": "нет сцены"},
                    "responseData": {"outputActive": True,
                                     "scenes": [{"sceneName": "B"}, {"sceneName": LONG_NAME}]}}}).encode()
                # ответ двумя кусками с ping между ними
                conn.sendall(_frame(response[:10], final=False) + _frame(b"hi", opcode=9)
                             + _frame(response[10:], opcode=0))


def test_client() -> None:
    server = socket.create_server(("127.0.0.1", 0))
    port = server.getsockname()[1]
    threading.Thread(target=_fake_obs, args=(server,), daemon=True).start()
    with obs.Obs("127.0.0.1", port, PASSWORD) as client:
        assert obs.scene_names(client) == [LONG_NAME, "B"]
        assert obs.run_command(client, "stream") == "Стрим запущен"
        assert obs.run_command(client, "scene", LONG_NAME) == f"Сцена «{LONG_NAME}»"
        try:
            obs.run_command(client, "scene", "нет такой")
        except obs.ObsError as exc:
            assert str(exc) == "нет сцены"
        else:
            raise AssertionError("ошибка запроса не замечена")
    for password, expected in (("wrong", "неверный пароль"), ("", "просит пароль")):
        try:
            with obs.Obs("127.0.0.1", port, password):
                raise AssertionError("пустили без пароля")
        except obs.ObsError as exc:
            assert expected in str(exc), exc
    server.close()


class _SceneObs:
    """Фейковый Obs: сцена "S" с источниками снизу вверх cam, game."""

    def __init__(self, enabled=True):
        self.enabled, self.calls = enabled, []

    def request(self, kind, **data):
        self.calls.append((kind, data))
        if kind == "GetCurrentProgramScene":
            return {"currentProgramSceneName": "S"}
        if kind == "GetSceneItemList":
            return {"sceneItems": [{"sourceName": "cam"}, {"sourceName": "game"}]}
        if kind == "GetSceneItemId":
            if data["sourceName"] != "cam":
                raise obs.ObsError("No scene items were found")
            return {"sceneItemId": 7}
        if kind == "GetSceneItemEnabled":
            return {"sceneItemEnabled": self.enabled}
        return {}


def test_source_visible() -> None:
    for enabled, text in ((True, "cam: скрыт"), (False, "cam: показан")):
        fake = _SceneObs(enabled)
        assert obs.run_command(fake, "source_visible", "cam") == text
        assert fake.calls[-1] == ("SetSceneItemEnabled", {"sceneName": "S", "sceneItemId": 7,
                                                          "sceneItemEnabled": not enabled})
    try:
        obs.run_command(_SceneObs(), "source_visible", "нет")
    except obs.ObsError as exc:
        assert str(exc) == "«нет» нет в текущей сцене «S»", exc
    else:
        raise AssertionError("источник не из сцены не замечен")
    assert obs.scene_sources(_SceneObs()) == ["game", "cam"]


def test_stream_confirm() -> None:
    calls, asks, confirm = [], [], [True]

    class Store:
        error = None

        def get(self):
            return Config(buttons={1: ObsAction("stream"), 2: ObsAction("record")})

    class FakeObs:
        def command(self, *args):
            calls.append(args[0])

    runner = ActionRunner(Store(), None, None, FakeObs(), confirm_stream=lambda: confirm[0],
                          notify=lambda *a: asks.append(a))
    runner.handle(1, True)
    assert calls == [] and len(asks) == 1                # первое нажатие только спрашивает
    runner.handle(1, True)
    assert calls == ["stream"]                           # второе выполняет
    runner.handle(1, True)
    assert calls == ["stream"] and len(asks) == 2        # третье — снова спрашивает
    runner._armed_at -= 60
    runner.handle(1, True)
    assert calls == ["stream"] and len(asks) == 3        # опоздали — не выполняем
    runner.handle(2, True)
    assert calls == ["stream", "record"]                 # запись без подтверждения
    confirm[0] = False
    runner.handle(1, True)
    assert calls == ["stream", "record", "stream"]


if __name__ == "__main__":
    test_client()
    test_source_visible()
    test_stream_confirm()
    print("OK")
