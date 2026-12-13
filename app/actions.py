"""Выполнение действий кнопок по конфигу."""

import logging
import threading
import time
from typing import Callable, Optional

import keys
import launcher
import webhook
from audio import AudioController
from config import (AudioAction, ConfigStore, HttpAction, KeyAction, LaunchAction, MacroAction, MacroStep, MediaAction,
                    ObsAction, OpenAction, PresetAction, TextAction)
from i18n import tr
from media import MediaController
from obs import ObsController

log = logging.getLogger("actions")

STEP_GAP = 0.02          # пауза между шагами макроса — программы успевают обработать комбинацию
CONFIRM_SECONDS = 3.0    # столько ждём второе нажатие для старта / стопа стрима


class MacroWorker:
    """Отдельный поток для текстов и макросов: длинный макрос не задерживает чтение кнопок.
    Пока выполняется один — новые запуски пропускаются (иначе тексты печатались бы вперемешку)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._busy = False

    @property
    def busy(self) -> bool:
        return self._busy

    def run(self, name: str, steps: tuple[MacroStep, ...]) -> bool:
        """Запустить в фоне. False — предыдущий ещё выполняется, этот пропущен."""
        with self._lock:
            if self._busy:
                log.info("%s: предыдущий макрос ещё выполняется — нажатие пропущено", name)
                return False
            self._busy = True
        threading.Thread(target=self._run, args=(name, steps), name="Macro", daemon=True).start()
        return True

    def _run(self, name: str, steps: tuple[MacroStep, ...]) -> None:
        try:
            for i, step in enumerate(steps):
                if i:
                    time.sleep(STEP_GAP)
                if step.kind == "keys":
                    keys.tap(step.vks)
                elif step.kind == "text":
                    keys.type_text(step.text)
                elif step.kind == "delay":
                    time.sleep(step.ms / 1000)
            log.info("%s: выполнен (%d шагов)", name, len(steps))
        except Exception:
            log.exception("%s: ошибка при выполнении", name)
        finally:
            self._busy = False


class ActionRunner:
    """Получает события кнопок и выполняет назначенные действия.

    key: клавиши зажимаются на нажатие кнопки и отпускаются на отпускание —
    кнопка ведёт себя как настоящая клавиша (push-to-talk, удержание Alt+Tab).
    media: команда плееру на нажатие кнопки.
    preset: переключить пресет на нажатие (сама смена — через switch_preset, его даёт main.py).
    audio: мьют микрофона, громкость / мьют программы на нажатие (AudioController).
    obs: команда OBS на нажатие; старт / стоп стрима — вторым нажатием (если включено подтверждение).
    launch / open: запуск файла / открытие ссылки, папки (launcher.py, отдельный поток).
    text / macro: напечатать текст / выполнить шаги макроса — в отдельном потоке (MacroWorker).
    """

    def __init__(self, store: ConfigStore, media: MediaController, audio: AudioController, obs: ObsController,
                 switch_preset: Optional[Callable[[str], None]] = None,
                 confirm_stream: Callable[[], bool] = lambda: True,
                 notify: Optional[Callable[[str, str], None]] = None,
                 preset_device: Callable[[], bool] = lambda: True):
        self._preset_device = preset_device
        self._store = store
        self._media = media
        self._audio = audio
        self._obs = obs
        self._confirm_stream = confirm_stream
        self._notify = notify
        self._armed_at: Optional[float] = None        # когда нажали «стрим» в первый раз
        self._switch_preset = switch_preset
        self._held: dict[int, tuple[int, ...]] = {}   # кнопка -> зажатые ею клавиши
        self.macros = MacroWorker()

    def handle(self, button: int, pressed: bool, from_device: bool = True) -> None:
        """from_device=False — «Выполнить сейчас» из программы: выключатель «Кнопкой на устройстве» не действует."""
        if not pressed:
            self._release_button(button)
            return

        action = self._store.get().buttons.get(button)
        if action is None:
            if self._store.error:
                log.error("Кнопка %d: не назначена — в config.json ошибка: %s", button, self._store.error)
            else:
                log.info("Кнопка %d: не назначена", button)
        elif isinstance(action, KeyAction):
            self._release_button(button)  # на случай потерянного «отпущена»
            keys.press(action.vks)
            self._held[button] = action.vks
            log.info("Кнопка %d: %s", button, action.keys)
        elif isinstance(action, MediaAction):
            log.info("Кнопка %d: %s → %s", button, action.app, action.command)
            self._media.command(action.app, action.command)
        elif isinstance(action, AudioAction):
            log.info("Кнопка %d: звук %s %s", button, action.command, action.app)
            self._audio.command(action.command, action.app, action.step)
        elif isinstance(action, ObsAction):
            log.info("Кнопка %d: OBS %s %s", button, action.command, action.target)
            if action.command == "stream" and self._confirm_stream() and not self._second_press():
                return
            self._obs.command(action.command, action.target)
        elif isinstance(action, PresetAction):
            log.info("Кнопка %d: пресет → %s", button, action.target)
            if from_device and not self._preset_device():
                log.info("Кнопка %d: переключение пресетов кнопкой устройства выключено (Пресеты)", button)
            elif self._switch_preset:
                self._switch_preset(action.target)
        elif isinstance(action, TextAction):
            log.info("Кнопка %d: текст (%d симв.)", button, len(action.text))
            self.macros.run(f"Кнопка {button}: текст", (MacroStep("text", text=action.text),))
        elif isinstance(action, LaunchAction):
            log.info("Кнопка %d: запуск %s", button, action.path)
            launcher.run_async("launch", action.path, action.args, self._notify)
        elif isinstance(action, OpenAction):
            log.info("Кнопка %d: открыть %s", button, action.target)
            launcher.run_async("open", action.target, notify=self._notify)
        elif isinstance(action, HttpAction):
            log.info("Кнопка %d: HTTP %s", button, action.method)
            webhook.send_async(action.method, action.url, action.body, self._notify)
        elif isinstance(action, MacroAction):
            log.info("Кнопка %d: макрос %r", button, action.macro)
            self.macros.run(f"Кнопка {button}: макрос {action.macro!r}", action.steps)

    def _second_press(self) -> bool:
        """True — это подтверждающее нажатие; иначе запомнить первое и попросить второе."""
        now = time.monotonic()
        if self._armed_at is not None and now - self._armed_at <= CONFIRM_SECONDS:
            self._armed_at = None
            return True
        self._armed_at = now
        if self._notify:
            self._notify(tr("Stream: press again"),
                         tr("Confirm within {seconds} seconds", seconds=f"{CONFIRM_SECONDS:.0f}"))
        return False

    def release_all(self) -> None:
        """Отпустить всё зажатое — например, если выдернули кабель с зажатой кнопкой."""
        for button in list(self._held):
            self._release_button(button)

    def _release_button(self, button: int) -> None:
        vks = self._held.pop(button, None)
        if vks:
            keys.release(vks)
