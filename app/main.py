"""DIY Stream Deck — программа на ПК: окно настройки + иконка в трее.

  py  app/main.py          — из терминала: лог виден в нём
  двойной клик по main.py  — консоль, созданная только для программы, закрывается (перезапуск через pythonw)
  app/streamdeck.pyw, ярлык из «Настроек» — сразу без консоли
  pyw app/main.py --tray   — сразу в трей, без окна (так запускает автозапуск)

Один процесс, один главный поток Qt. Ядро работает в своих потоках, как раньше:
  DeviceReader (поток порта) → ActionRunner выполняет действие сразу в этом потоке,
  параллельно событие уходит в интерфейс сигналом Qt (CoreBridge).
  MediaController — свой поток с asyncio, AudioController и ObsController — по своему потоку.

Лог пишется в streamdeck.log (app/ или папка данных в %LOCALAPPDATA% в собранной версии). config.json можно править на ходу —
он перечитывается сам через пару секунд после сохранения.
"""

import copy
import ctypes
import logging
import os
import sys
import threading
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

import startup_check
import i18n
import paths
from paths import LOG_PATH
from i18n import tr

if "--self-check" in sys.argv[1:]:    # проверка сборки: ни mutex, ни порта, ни окон; результат — в файл из следующего аргумента
    import selfcheck
    sys.exit(selfcheck.run(sys.argv[sys.argv.index("--self-check") + 1:]))

startup_check.ensure_or_exit()      # до PySide6 и модулей, которые его тянут: нет библиотек — понятное окно
try:
    paths.prepare_data_dir()        # первый запуск собранной версии: папка данных и комплектный config.json
except OSError as exc:
    startup_check.show_error("DIY Stream Deck", tr("The program could not prepare its data folder {path}: {error}",
                                                   path=paths.DATA_DIR, error=exc))
    sys.exit(1)

from PySide6.QtCore import QCoreApplication, QProcess, QTimer
from PySide6.QtWidgets import QApplication

from actions import ActionRunner
from audio import AudioController
import firmware
from config import CONFIG_PATH, ConfigError, ConfigStore, parse_macros
import hidmap
from device import DeviceReader
from gui import single_instance, theme, winframe
from gui.bridge import CoreBridge
from gui.buttons_page import ButtonsPage
from gui.device_page import DevicePage
from gui.hotkeys import GlobalHotkeys
from gui.integrations_page import IntegrationsPage
from gui.preset_ops import PresetOps
from gui.macros_page import MacrosPage
from gui.presets_page import PresetsPage
from gui.tray_icon import TrayIcon
from gui.window import MainWindow
from gui.settings_page import SettingsPage
from media import MediaController
from obs import ObsController
from settings import Settings
import presets
import system

CONFIG_CHECK_MS = 2000
RESTART_FLAG = "--restarted"    # новый процесс после смены языка: ждёт, пока старый выйдет
RESTART_WAIT_S = 10         # сколько ждать mutex старого процесса
RESTART_POLL_S = 0.25
RUN_NOW_HOLD_MS = 80        # «Выполнить сейчас»: сколько держать клавиши

log = logging.getLogger("main")

ERROR_NOTIFY_INTERVAL = 30.0
_error_limit = startup_check.RateLimiter(ERROR_NOTIFY_INTERVAL)
_error_notify: list = [None]    # bridge.notify.emit, когда мост создан (emit безопасен из любого потока)
_tray: list = [None]            # иконка трея, чтобы убрать её при падении на старте
_started = [False]            # трей показан: дальше ошибки идут уведомлением, а не окном


def report_error(exc_type, exc_value) -> None:
    """Короткое уведомление о необработанной ошибке (не чаще раза в 30 с)."""
    notify = _error_notify[0]
    if notify is None or not _error_limit.allow():
        return
    brief = f"{exc_type.__name__}: {str(exc_value)[:100]}" if str(exc_value) else exc_type.__name__
    try:
        notify(tr("DIY Stream Deck"), tr("Internal error: {error}. Details are in the log {path}", error=brief, path=paths.LOG_PATH))
    except Exception:
        pass


def setup_logging() -> None:
    handlers: list[logging.Handler] = [
        RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=1, encoding="utf-8"),
    ]
    if sys.stderr is not None:          # под pyw консоли нет
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)-7s %(name)-8s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")

    # Необработанные ошибки (в т.ч. в слотах Qt) — в лог, а не в несуществующую консоль.
    def on_exception(exc_type, exc_value, exc_tb) -> None:
        log.critical("Необработанная ошибка", exc_info=(exc_type, exc_value, exc_tb))
        report_error(exc_type, exc_value)

    def on_thread_exception(args) -> None:
        log.critical("Необработанная ошибка в потоке %s", args.thread.name if args.thread else "?",
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
        report_error(args.exc_type, args.exc_value)

    sys.excepthook = on_exception
    threading.excepthook = on_thread_exception


def main() -> int:
    """Запуск. Ошибка до показа трея — окном с путём к журналу (под pythonw трассировки не видно)."""
    try:
        return _run()
    except Exception as exc:
        if not logging.getLogger().handlers:
            try:
                setup_logging()
            except Exception:
                pass
        log.critical("Ошибка при запуске", exc_info=True)
        if _started[0]:
            raise
        if _tray[0] is not None:
            try:
                _tray[0].hide()
            except Exception:
                pass
        try:
            single_instance.release()
        except Exception:
            pass
        startup_check.show_error(
            "DIY Stream Deck",
            tr("The program could not start.\n\n{error}\n\nDetails are in the log:\n{path}",
               error=f"{type(exc).__name__}: {str(exc)[:200]}", path=LOG_PATH))
        return 1


def _run() -> int:
    # Запустили двойным кликом по main.py — Windows создала консоль только для нас: перезапускаемся
    # через pythonw.exe, а этот процесс (и окно консоли вместе с ним) сразу закрывается.
    if system.relaunch_without_console(sys.argv[1:]):
        return 0

    QCoreApplication.setOrganizationName("DIYStreamDeck")   # для QSettings (положение окна)
    QCoreApplication.setApplicationName("Стримдек")
    winframe.set_app_id("DIYStreamDeck.App")
    app = QApplication(sys.argv)
    paths.clean_frozen_environment()    # после QApplication: Qt уже запомнил пути плагинов

    restarted = RESTART_FLAG in sys.argv[1:]
    got_lock = single_instance.acquire()
    if restarted and not got_lock:
        # Перезапуск из настроек: старый процесс ещё закрывает порт и выходит — ждём его mutex.
        deadline = time.monotonic() + RESTART_WAIT_S
        while not got_lock and time.monotonic() < deadline:
            single_instance.release()
            time.sleep(RESTART_POLL_S)
            got_lock = single_instance.acquire()
    if not got_lock and restarted:
        # Старый процесс не вышел: просить его показать окно нельзя — он как раз закрывается.
        setup_logging()
        log.error("Перезапуск: предыдущая копия не вышла за %s с", RESTART_WAIT_S)
        i18n.set_language(Settings().get("language"))
        startup_check.show_error(
            "DIY Stream Deck",
            tr("Could not restart DIY Stream Deck: the previous copy is still running. Start it again from the shortcut."))
        return 1
    if not got_lock:
        if not single_instance.ask_running_to_show():
            ctypes.windll.user32.MessageBoxW(None, tr("Stream Deck is already running - see the tray icon."), tr("DIY Stream Deck"), 0x40)
        return 0

    setup_logging()
    log.info("Запуск")

    app.setQuitOnLastWindowClosed(False)    # закрытие окна — в трей, выход — из меню трея
    theme.load_fonts()
    app.setFont(theme.ui_font())
    app.setStyleSheet(theme.STYLESHEET)

    # --- ядро ---
    store = ConfigStore()
    media = MediaController()
    audio = AudioController()
    settings = Settings()
    i18n.set_language(settings.get("language"))
    obs = ObsController(lambda: (settings.get("obs_host"), settings.get("obs_port"), settings.get("obs_password")))
    switch_source = [""]   # кто сменил пресет: "device" / "hotkey" — для текста уведомления

    def switch_preset(target: str) -> None:
        """Кнопка «Следующий пресет» / «Переключить на пресет». Вызывается из потока порта —
        update() атомарный, а окно и трей узнают о смене через on_change → сигнал."""
        switch_source[0] = "device"
        try:
            store.update(lambda data: presets.set_active(data, presets.resolve(data, target)))
        except (ConfigError, OSError, KeyError) as exc:
            switch_source[0] = ""
            log.warning("Пресет не переключён: %s", exc)

    bridge = CoreBridge()
    runner = ActionRunner(store, media, audio, obs, switch_preset=switch_preset,
                          confirm_stream=lambda: settings.get("confirm_stream"), notify=bridge.notify.emit,
                          preset_device=lambda: settings.get("preset_device"))
    audio.on_mic = bridge.mic_changed.emit
    obs.on_notify = bridge.notify.emit
    media.on_notify = bridge.notify.emit
    _error_notify[0] = bridge.notify.emit
    device_commands: list[str] = []   # что отправлено плате для активного пресета (K/C — действие делает плата)

    sync_lock = threading.Lock()

    def sync_device() -> None:
        """Единственное место: активный пресет изменился (запуск, перечитывание файла, переключение) —
        отправить плате назначения кнопок режима KEY. Может вызваться из потока порта."""
        with sync_lock:     # иначе более старый пресет может перезаписать свежий
            device_commands[:] = hidmap.preset_commands(store.raw())
            pins = settings.get("pins")
            # битые pins в settings.json не шлём: иначе S затрёт пины в EEPROM платы умолчаниями
            led = hidmap.led_command(settings.get("led_indicator") is not False)
            reader.set_commands(([hidmap.pins_command(pins)] if hidmap.valid_pins(pins) else []) + [led] + device_commands)

    def on_config_change() -> None:
        sync_device()
        bridge.config_changed.emit()    # только сигнал: вызов может прийти из потока порта

    store.on_change = on_config_change

    suppress_actions = threading.Event()   # идёт «Тест кнопок» в разделе «Устройство»

    def on_event(button: int, pressed: bool) -> None:      # поток порта
        bridge.button_event.emit(button, pressed)
        if pressed and suppress_actions.is_set():
            return          # тест: только журнал; отпускания пропускаем, чтобы зажатое всегда отпускалось
        if pressed and hidmap.handled_by_device(device_commands, button):
            return          # K/C: клавишу нажала сама плата; U всегда в runner — пресет мог смениться, пока кнопка зажата
        runner.handle(button, pressed)

    def on_status(port: Optional[str]) -> None:            # поток порта
        if port is None:
            runner.release_all()
        bridge.device_status.emit(port)

    reader = DeviceReader(on_event, on_status, suppress_actions)
    reader.preferred_port = settings.get("port") or None
    sync_device()

    # --- интерфейс ---
    window = MainWindow()
    window.close_to_tray = settings.get("close_to_tray")
    tray = TrayIcon(CONFIG_PATH, LOG_PATH)
    tray.notifications_enabled = settings.get("notifications")
    _tray[0] = tray
    preset_ops = PresetOps(store.update, store.raw)

    def save_buttons(data: dict) -> None:
        """Сохранить правку кнопок из окна. Включённый пресет берём из файла, а не из копии окна:
        его могли только что переключить из трея (а в 4b — кнопкой на устройстве)."""
        snapshot = copy.deepcopy(data)

        def mutate(current: dict) -> None:
            active = current.get("active_preset")
            current.clear()
            current.update(snapshot)
            if active in current.get("presets", {}):
                current["active_preset"] = active

        store.update(mutate)

    def run_button(number: int) -> None:
        """«Выполнить сейчас» — как короткое нажатие на устройстве."""
        runner.handle(number, True, from_device=False)
        QTimer.singleShot(RUN_NOW_HOLD_MS, lambda: runner.handle(number, False, from_device=False))

    buttons_page = ButtonsPage(save_config=save_buttons, run_button=run_button,
                               request_media_sessions=media.request_sessions, preset_ops=preset_ops,
                               request_audio_apps=audio.request_apps, request_obs_names=obs.request_names)
    window.set_page("buttons", buttons_page)
    presets_page = PresetsPage(preset_ops)
    window.set_page("presets", presets_page)

    def edit_preset(preset_id: str) -> None:
        buttons_page.view_preset(preset_id)
        window.show_section("buttons")

    presets_page.edit_requested.connect(edit_preset)

    macros_page = MacrosPage(store.update)
    window.set_page("macros", macros_page)

    def run_macro(macro_id: str) -> None:
        """«Проверить» в «Макросах» — тем же потоком, что и кнопки."""
        steps = parse_macros(store.raw()).get(macro_id)
        if steps is not None:
            runner.macros.run(f"Macro {macro_id!r} (test)", steps)

    def open_macro(macro_id: str) -> None:
        macros_page.select(macro_id)
        window.show_section("macros")

    macros_page.run_requested.connect(run_macro)
    buttons_page.open_macro_requested.connect(open_macro)

    window.set_page("integrations", IntegrationsPage(settings, obs.check))

    device_page = DevicePage(get_busy_port=lambda: reader.busy_port, chosen_port=settings.get("port"),
                            pins=settings.get("pins"), led=settings.get("led_indicator") is not False,
                            flash=lambda progress, done: firmware.start(reader, progress, done))
    window.set_page("device", device_page)
    device_page.reconnect_requested.connect(reader.reconnect)

    def save_pins(pins: list) -> None:
        settings.set("pins", pins)
        sync_device()

    device_page.pins_changed.connect(save_pins)

    def save_led(on: bool) -> None:
        settings.set("led_indicator", on)
        sync_device()

    device_page.led_changed.connect(save_led)
    device_page.suppress_changed.connect(lambda on: suppress_actions.set() if on else suppress_actions.clear())
    bridge.device_status.connect(device_page.set_port)

    def choose_port(port: str) -> None:
        settings.set("port", port)
        reader.set_preferred_port(port or None)

    device_page.port_chosen.connect(choose_port)

    hotkeys = GlobalHotkeys()

    def preset_by_number(number: int) -> None:
        order = presets.ids(store.raw())
        if 1 <= number <= len(order):
            switch_source[0] = "hotkey"
            if not preset_ops.activate(order[number - 1]):
                switch_source[0] = ""

    hotkeys.open_requested.connect(window.bring_to_front)
    hotkeys.preset_requested.connect(preset_by_number)
    settings_page = SettingsPage(settings, store, CONFIG_PATH, LOG_PATH, hotkeys)
    presets_page.set_hotkeys_enabled(settings.get("hotkey_presets"))
    presets_page.set_device_enabled(settings.get("preset_device"))
    presets_page.device_toggled.connect(lambda on: settings.set("preset_device", on))
    # двусторонняя синхронизация: set_* не шлёт сигналов, петли нет
    settings_page.preset_hotkeys_changed.connect(presets_page.set_hotkeys_enabled)

    def hotkeys_from_presets(on: bool) -> None:
        settings_page.set_preset_hotkeys(on)
        settings_page._on_hotkey("hotkey_presets", on)

    presets_page.hotkeys_toggled.connect(hotkeys_from_presets)
    window.set_page("settings", settings_page)
    settings_page.close_to_tray_changed.connect(lambda on: setattr(window, "close_to_tray", on))
    settings_page.notifications_changed.connect(lambda on: setattr(tray, "notifications_enabled", on))
    bridge.button_event.connect(device_page.on_button_event)

    def refresh_status() -> None:
        window.set_status(bridge.port, store.error)
        tray.update_state(bridge.port, store.error)
        buttons_page.set_connected(bridge.port is not None)

    last_active: list[Optional[str]] = [None]

    def refresh_config() -> None:
        data, error = store.raw(), store.error
        buttons_page.set_config(data, error)
        presets_page.set_config(data, error)
        macros_page.set_config(data, error)
        device_page.set_config(data)
        active = presets.active(data)
        tray.set_presets([(pid, presets.title(data, pid), presets.color(data, pid)) for pid in presets.ids(data)],
                         active, enabled=not error)
        # Пресет сменился, а окна не видно (трей, позже — кнопка на устройстве) — сказать об этом.
        source, switch_source[0] = switch_source[0], ""
        if last_active[0] is not None and active != last_active[0] and not window.isActiveWindow():
            how = {"device": tr("Switched with a device button"), "hotkey": tr("Switched with a hotkey")}
            tray.notify(tr("Preset \"{name}\"", name=presets.title(data, active)), how.get(source, tr("Switched")))
        last_active[0] = active
        refresh_status()

    bridge.device_status.connect(lambda port: refresh_status())
    bridge.config_changed.connect(refresh_config)
    bridge.button_event.connect(buttons_page.on_button_event)
    bridge.notify.connect(lambda title, message: tray.notify(title, message))
    bridge.mic_changed.connect(lambda muted: tray.notify(
        tr("Microphone muted") if muted else tr("Microphone on"), tr("Toggled with a Stream Deck button")))

    def quit_app() -> None:
        window.quitting = True
        window.close()
        app.quit()

    def restart_app() -> None:
        """Запустить новую копию программы и выйти обычным путём (порт и ресурсы закроет shutdown)."""
        flags = [a for a in sys.argv[1:] if a != RESTART_FLAG] + [RESTART_FLAG]
        args = flags if paths.FROZEN else [str(Path(sys.argv[0]).resolve())] + flags   # в сборке argv[0] — сам exe
        if paths.FROZEN:
            os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"   # новая копия — самостоятельный процесс, не «дочерний» этого
        if QProcess.startDetached(sys.executable, args):
            quit_app()
        else:
            os.environ.pop("PYINSTALLER_RESET_ENVIRONMENT", None)
            log.error("Не удалось перезапустить программу: %s %s", sys.executable, args)
            tray.notify(tr("DIY Stream Deck"), tr("Could not restart. Please start the app again manually."))

    hint_shown = False

    def on_hidden_to_tray() -> None:
        nonlocal hint_shown
        if not hint_shown:
            tray.notify(tr("Stream Deck is running in the tray"), tr("Buttons keep working. To quit, use the icon menu."))
            hint_shown = True

    tray.open_requested.connect(window.bring_to_front)
    tray.reconnect_requested.connect(reader.reconnect)
    tray.preset_chosen.connect(lambda pid: preset_ops.activate(pid))
    tray.quit_requested.connect(quit_app)
    window.quit_requested.connect(quit_app)
    settings_page.restart_requested.connect(restart_app)
    window.hidden_to_tray.connect(on_hidden_to_tray)
    show_server = single_instance.ShowRequestServer()
    show_server.show_requested.connect(window.bring_to_front)

    config_timer = QTimer()
    config_timer.timeout.connect(store.check_changed)
    config_timer.start(CONFIG_CHECK_MS)

    def shutdown() -> None:
        buttons_page.flush()        # не потерять подпись, набранную за последние полсекунды
        macros_page.flush()
        hotkeys.unregister_all()
        config_timer.stop()
        reader.stop()
        runner.release_all()
        media.stop()
        audio.stop()
        obs.stop()
        tray.hide()
        log.info("Выход")

    app.aboutToQuit.connect(shutdown)

    # --- старт ---
    tray.show()
    refresh_config()
    if restarted or "--tray" not in sys.argv[1:]:   # после перезапуска из настроек — снова окно настроек
        window.show()
        if restarted:
            window.show_section("settings")
    media.start()
    reader.start()
    log.info("Работаю. Окно — по клику на иконку в трее, выход — через её меню.")
    _started[0] = True
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
