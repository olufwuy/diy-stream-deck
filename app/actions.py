"""Выполнение действий кнопок по конфигу."""

import logging
from typing import Callable, Optional

import keys
from config import ConfigStore, KeyAction, MediaAction, PresetAction
from media import MediaController

log = logging.getLogger("actions")


class ActionRunner:
    """Получает события кнопок и выполняет назначенные действия.

    key: клавиши зажимаются на нажатие кнопки и отпускаются на отпускание —
    кнопка ведёт себя как настоящая клавиша (push-to-talk, удержание Alt+Tab).
    media: команда плееру на нажатие кнопки.
    preset: переключить пресет на нажатие (сама смена — через switch_preset, его даёт main.py).
    """

    def __init__(self, store: ConfigStore, media: MediaController,
                 switch_preset: Optional[Callable[[str], None]] = None):
        self._store = store
        self._media = media
        self._switch_preset = switch_preset
        self._held: dict[int, tuple[int, ...]] = {}   # кнопка -> зажатые ею клавиши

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
        elif isinstance(action, PresetAction):
            log.info("Кнопка %d: пресет → %s", button, action.target)
            if self._switch_preset:
                self._switch_preset(action.target)

    def release_all(self) -> None:
        """Отпустить всё зажатое — например, если выдернули кабель с зажатой кнопкой."""
        for button in list(self._held):
            self._release_button(button)

    def _release_button(self, button: int) -> None:
        vks = self._held.pop(button, None)
        if vks:
            keys.release(vks)
