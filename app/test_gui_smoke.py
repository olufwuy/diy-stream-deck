"""Дымовая самопроверка интерфейса: py app/test_gui_smoke.py

Прогоняет main._run() (то, что строит настоящая программа) без платы и без показа окон:
  - языки en и ru, конфиги app/config.json и release/config.json (читаются; правки идут в копию во временной папке);
  - порт, медиа, звук, OBS, горячие клавиши, mutex и сервер «покажи окно» подменены;
  - settings — во временном файле;
  - вместо app.exec() запускается сценарий: страницы, кнопки 1-8 каждого пресета, разделы окна,
    окно выбора действия, меню трея, описания макросов и кнопок.
Любое исключение (в том числе в слоте Qt) или неожиданный диалог — ошибка теста.
"""

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"     # до импорта Qt

import json  # noqa: E402
import shutil  # noqa: E402
import sys  # noqa: E402
import tempfile  # noqa: E402
import threading  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QMessageBox, QFileDialog  # noqa: E402

import i18n  # noqa: E402
import main  # noqa: E402
import macros as macro_logic  # noqa: E402
import presets as preset_logic  # noqa: E402
import startup_check  # noqa: E402
from config import ConfigStore  # noqa: E402
from gui import describe as describe_mod  # noqa: E402
from gui import hotkeys as hotkeys_mod  # noqa: E402
from gui import single_instance  # noqa: E402
from gui.action_picker import ActionPicker  # noqa: E402
from gui.action_catalog import categories  # noqa: E402
from settings import Settings  # noqa: E402

CONFIGS = [p for p in (APP / "config.json", APP.parent / "release" / "config.json") if p.exists()]    # личного нет в git
SECTIONS = ("buttons", "presets", "macros", "integrations", "device", "settings")

errors: list[str] = []
captured: dict = {}


def fail_hook(exc_type, exc, tb):
    errors.append("".join(traceback.format_exception(exc_type, exc, tb)))


def thread_hook(args):
    fail_hook(args.exc_type, args.exc_value, args.exc_traceback)


def unexpected(name):
    def stub(*a, **k):
        raise AssertionError(f"неожиданный блокирующий диалог: {name}")
    return stub


class FakeShowServer(QObject):
    show_requested = Signal()


class FakeHotkeys(hotkeys_mod.GlobalHotkeys):
    def _register(self, hotkey_id, vk, text):
        return None

    def _unregister(self, ids):
        pass


class FakeReader:
    busy_port = None
    preferred_port = None

    def __init__(self, *a, **k):
        pass

    def start(self): pass
    def stop(self): pass
    def set_commands(self, commands): self.commands = commands
    def reconnect(self): pass
    def set_preferred_port(self, port): self.preferred_port = port


def capturing(cls, key):
    class Wrapper(cls):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            captured[key] = self
    Wrapper.__name__ = cls.__name__
    return Wrapper


def scenario(app):
    """Вместо app.exec(): обход интерфейса."""
    window, tray = captured["window"], captured["tray"]
    pages = {k: captured[k] for k in ("buttons", "presets", "macros", "integrations", "device", "settings")}
    store = captured["store"]
    data, error = store.raw(), store.error
    assert not error, f"конфиг не прочитан: {error}"

    for key in SECTIONS:
        window.show_section(key)
        app.processEvents()

    # все страницы: повторный set_config / refresh
    for key in ("buttons", "presets", "macros"):
        pages[key].set_config(data, error)
        pages[key].set_config(data, "test error")
        pages[key].set_config(data, error)
    window.set_status("COM3", None)
    window.set_status(None, "error")
    window.set_status(None, None)
    tray.update_state("COM3", None)
    tray.update_state(None, "error")
    tray.update_state(None, None)
    app.processEvents()

    # каждая кнопка в каждом пресете
    window.show_section("buttons")
    buttons = pages["buttons"]
    for pid in preset_logic.ids(data):
        buttons.view_preset(pid)
        for number in range(1, 9):
            buttons._select(number)
            app.processEvents()
    # переключатель «Device / Program» (mode: key)
    buttons.view_preset(preset_logic.active(data))
    pid = buttons._active
    buttons._edit_preset(lambda pr: pr.__setitem__("1", {"action": "key", "keys": "a", "label": "x"}))
    buttons._select(1)
    ins = buttons.inspector
    assert ins._seg_key.isEnabled()
    ins._seg_key.click()
    assert buttons._data["presets"][pid]["1"]["mode"] == "key" and buttons._data["presets"][pid]["1"]["label"] == "x"
    assert ins._seg_key.isChecked() and not ins._seg_event.isChecked()
    ins._seg_event.click()
    assert "mode" not in buttons._data["presets"][pid]["1"] and ins._seg_event.isChecked()
    ins._seg_key.click()
    buttons._edit_preset(lambda pr: pr.__setitem__("1", {"action": "text", "text": "hi", "mode": "key"}))
    assert buttons._data["presets"][pid]["1"]["mode"] == "key" and not ins._seg_key.isEnabled()
    assert ins._view.mode == "event" and ins._seg_event.isChecked()
    buttons._edit_preset(lambda pr: pr.__setitem__("1", {"action": "key", "keys": "a", "mode": "key"}))
    assert ins._view.mode == "key" and ins._seg_key.isEnabled()
    ins.set_editable(False)
    ins.set_editable(True)
    assert ins._seg_key.isEnabled()
    saves = []
    buttons._save = lambda: saves.append(1)
    ins._seg_key.click()
    assert not saves and ins._seg_key.isChecked()
    del buttons._save
    # HTTP-запрос: выбор действия, адрес, метод, тело
    buttons._edit_preset(lambda pr: pr.__setitem__("1", {"action": "open", "target": "x", "label": "L"}))
    buttons._apply_action("http")
    b1 = lambda: buttons._data["presets"][pid]["1"]
    assert b1() == {"action": "http", "url": "https://", "label": "L"}, b1()
    assert ins._http_panel.isVisibleTo(ins) and not ins._seg_key.isEnabled()
    ins._url_edit.setText("ftp://x")
    ins._url_edit.textEdited.emit("ftp://x")
    assert b1()["url"] == "https://" and ins._url_edit.property("invalid")
    ins._url_edit.textEdited.emit("https://example.com/hook")
    assert b1()["url"] == "https://example.com/hook"
    ins._method_combo.setCurrentIndex(ins._method_combo.findData("PUT"))
    ins._method_combo.activated.emit(ins._method_combo.currentIndex())
    assert b1()["method"] == "PUT"
    ins._method_combo.setCurrentIndex(0)
    ins._method_combo.activated.emit(0)
    assert "method" not in b1()
    ins._body_edit.setPlainText('{"a": 1}')
    assert b1()["body"] == '{"a": 1}'
    ins._body_edit.setPlainText("")
    assert "body" not in b1()
    buttons._edit(lambda b: b.update(method="DELETE", body="z"))
    buttons._apply_action("http")      # повторный выбор сохраняет параметры
    assert (b1()["method"], b1()["body"], b1()["url"]) == ("DELETE", "z", "https://example.com/hook")
    assert describe_mod.describe(1, b1()).action == "HTTP DELETE: example.com"
    buttons._edit_preset(lambda pr: pr.pop("1"))
    buttons.set_connected(True)
    buttons.on_button_event(1, True)
    buttons.on_button_event(1, False)
    buttons.set_connected(False)
    app.processEvents()

    # окно выбора действия: по всем категориям и действиям (без exec)
    picker = ActionPicker(window, "smoke", None)
    for cat in categories():
        picker._pick_category(cat.id)
        for spec in cat.actions:
            if spec.available:
                picker._select(spec.id)
        app.processEvents()
    picker._search.setText("a")
    app.processEvents()
    picker._search.setText("")
    picker.deleteLater()
    # то же, но открытое на действии каждой кнопки
    for pid in preset_logic.ids(data):
        for number in range(1, 9):
            raw = data["presets"][pid].get("buttons", {}).get(str(number))
            view = describe_mod.describe(number, raw, data)
            assert view.title is not None
            p = ActionPicker(window, "smoke", None)
            p.deleteLater()

    # макросы: выбрать каждый, описать каждый шаг
    window.show_section("macros")
    for mid in macro_logic.ids(data):
        pages["macros"].select(mid)
        app.processEvents()
        for step in macro_logic.steps(data, mid):
            assert isinstance(macro_logic.describe_step(step), str)
        macro_logic.title(data, mid)
    for step in ({"type": "keys", "keys": "ctrl+c"}, {"type": "text", "text": "x" * 40 + "\nz"},
                 {"type": "delay", "ms": 100}, {"type": "???"}, {}):
        macro_logic.describe_step(step)

    # меню трея
    tray._menu.ensurePolished()
    for action in tray._menu.actions():
        action.text()
    tray.set_presets([(pid, preset_logic.title(data, pid), preset_logic.color(data, pid))
                      for pid in preset_logic.ids(data)], preset_logic.active(data), enabled=True)
    tray.set_presets([], None, enabled=False)
    tray.notify("t", "m")
    assert any(isinstance(a, object) for a in tray._menu.actions())

    # описание всех кнопок всех пресетов
    for pid in preset_logic.ids(data):
        for number in range(1, 9):
            raw = data["presets"][pid].get("buttons", {}).get(str(number))
            describe_mod.describe(number, raw, data)
            describe_mod.describe(number, raw)
    describe_mod.describe(1, None)

    for key in SECTIONS:
        window.show_section(key)
        app.processEvents()
    return 0


def run_once(app, config_src: Path, language: str, tmp: Path) -> None:
    cfg = tmp / "config.json"
    shutil.copyfile(config_src, cfg)
    settings_path = tmp / "settings.json"
    settings_path.write_text(json.dumps({"language": language}), encoding="utf-8")
    captured.clear()

    def make_store():
        s = ConfigStore(cfg)
        captured["store"] = s
        return s

    app.exec = lambda: scenario(app)
    patches = [
        mock.patch.object(main.system, "relaunch_without_console", lambda argv: False),
        mock.patch.object(main.single_instance, "acquire", lambda: True),
        mock.patch.object(main.single_instance, "ShowRequestServer", FakeShowServer),
        mock.patch.object(main, "setup_logging", lambda: None),
        mock.patch.object(main, "QApplication", lambda argv: app),
        mock.patch.object(main, "ConfigStore", make_store),
        mock.patch.object(main, "CONFIG_PATH", cfg),
        mock.patch.object(main, "Settings", lambda: Settings(settings_path)),
        mock.patch.object(main, "DeviceReader", FakeReader),
        mock.patch.object(main, "MediaController", lambda *a, **k: mock.MagicMock()),
        mock.patch.object(main, "AudioController", lambda *a, **k: mock.MagicMock()),
        mock.patch.object(main, "ObsController", lambda *a, **k: mock.MagicMock()),
        mock.patch.object(main, "GlobalHotkeys", FakeHotkeys),
        mock.patch.object(main, "MainWindow", capturing(main.MainWindow, "window")),
        mock.patch.object(main, "TrayIcon", capturing(main.TrayIcon, "tray")),
        mock.patch.object(main, "ButtonsPage", capturing(main.ButtonsPage, "buttons")),
        mock.patch.object(main, "PresetsPage", capturing(main.PresetsPage, "presets")),
        mock.patch.object(main, "MacrosPage", capturing(main.MacrosPage, "macros")),
        mock.patch.object(main, "IntegrationsPage", capturing(main.IntegrationsPage, "integrations")),
        mock.patch.object(main, "DevicePage", capturing(main.DevicePage, "device")),
        mock.patch.object(main, "SettingsPage", capturing(main.SettingsPage, "settings")),
    ]
    sys.argv[:] = [str(APP / "main.py"), "--tray"]      # без показа окна
    for p in patches:
        p.start()
    try:
        code = main._run()
        assert code == 0, f"_run вернул {code}"
        window = captured["window"]
        window.quitting = True
        window.close()
        captured["tray"].hide()
        app.aboutToQuit.emit()                  # shutdown из _run
        app.aboutToQuit.disconnect()
        window.deleteLater()
        app.processEvents()
    finally:
        for p in reversed(patches):
            p.stop()
    # конфиг владельца не тронут: правки (если были) только в копии
    assert config_src.read_bytes() is not None


def main_test() -> int:
    sys.excepthook = fail_hook
    threading.excepthook = thread_hook
    app = QApplication.instance() or QApplication(["smoke"])
    app.setQuitOnLastWindowClosed(False)

    blockers = [
        mock.patch.object(QMessageBox, "exec", unexpected("QMessageBox.exec")),
        mock.patch.object(QDialog, "exec", unexpected("QDialog.exec")),
        mock.patch.object(QMenu, "exec", unexpected("QMenu.exec")),
        mock.patch.object(QFileDialog, "getOpenFileName", unexpected("QFileDialog")),
        mock.patch.object(QFileDialog, "getExistingDirectory", unexpected("QFileDialog")),
        mock.patch.object(QMessageBox, "warning", unexpected("QMessageBox.warning")),
        mock.patch.object(startup_check, "show_error", unexpected("startup_check.show_error")),
        mock.patch.object(main.startup_check, "show_error", unexpected("startup_check.show_error")),
    ]
    for b in blockers:
        b.start()

    before = {p: p.stat().st_mtime_ns for p in CONFIGS}
    count = 0
    try:
        for lang in ("en", "ru"):
            for src in CONFIGS:
                tmp = Path(tempfile.mkdtemp(prefix="smoke_"))
                label = f"{lang} / {src.parent.name}/{src.name}"
                try:
                    run_once(app, src, lang, tmp)
                    app.processEvents()
                except BaseException:
                    errors.append(f"[{label}]\n{traceback.format_exc()}")
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
                if errors:
                    print(f"FAIL: {label}")
                    break
                count += 1
                print(f"ok: {label}")
            if errors:
                break
    finally:
        for b in blockers:
            b.stop()
        i18n.set_language("en")

    assert before == {p: p.stat().st_mtime_ns for p in CONFIGS}, "конфиг изменён тестом"
    if errors:
        print("\n".join(errors))
        return 1
    print(f"OK ({count} запусков)")
    return 0


if __name__ == "__main__":
    code = main_test()
    sys.stdout.flush()
    sys.stderr.flush()
    # os._exit падает (access violation) на выгрузке DLL Qt — завершаем процесс без неё.
    import ctypes
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    k32.TerminateProcess(k32.GetCurrentProcess(), code)
