"""Выполнение действий кнопок по конфигу."""

import logging
import threading
import time
from typing import Callable, Optional

import keys
from audio import AudioController
from config import (AudioAction, ConfigStore, KeyAction, MacroAction, MacroStep, MediaAction, PresetAction,
                    TextAction)
from media import MediaController

log = logging.getLogger("actions")

STEP_GAP = 0.02          # пауза между шагами макроса — программы успевают обработать комбинацию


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
    text / macro: напечатать текст / выполнить шаги макроса — в отдельном потоке (MacroWorker).
    """

    def __init__(self, store: ConfigStore, media: MediaController, audio: AudioController,
                 switch_preset: Optional[Callable[[str], None]] = None):
        self._store = store
        self._media = media
        self._audio = audio
        self._switch_preset = switch_preset
        self._held: dict[int, tuple[int, ...]] = {}   # кнопка -> зажатые ею клавиши
        self.macros = MacroWorker()

    def handle(self, button: int, pressed: bool) -> None:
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
        elif isinstance(action, PresetAction):
            log.info("Кнопка %d: пресет → %s", button, action.target)
            if self._switch_preset:
                self._switch_preset(action.target)
        elif isinstance(action, TextAction):
            log.info("Кнопка %d: текст (%d симв.)", button, len(action.text))
            self.macros.run(f"Кнопка {button}: текст", (MacroStep("text", text=action.text),))
        elif isinstance(action, MacroAction):
            log.info("Кнопка %d: макрос %r", button, action.macro)
            self.macros.run(f"Кнопка {button}: макрос {action.macro!r}", action.steps)

    def release_all(self) -> None:
        """Отпустить всё зажатое — например, если выдернули кабель с зажатой кнопкой."""
        for button in list(self._held):
            self._release_button(button)

    def _release_button(self, button: int) -> None:
        vks = self._held.pop(button, None)
        if vks:
            keys.release(vks)
