"""Выполнение действий кнопок по конфигу."""

import logging

import keys
from config import ConfigStore, KeyAction, MediaAction
from media import MediaController

log = logging.getLogger("actions")


class ActionRunner:
    """Получает события кнопок и выполняет назначенные действия.

    key: клавиши зажимаются на нажатие кнопки и отпускаются на отпускание —
    кнопка ведёт себя как настоящая клавиша (push-to-talk, удержание Alt+Tab).
    media: команда плееру на нажатие кнопки.
    """

    def __init__(self, store: ConfigStore, media: MediaController):
        self._store = store
        self._media = media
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

    def release_all(self) -> None:
        """Отпустить всё зажатое — например, если выдернули кабель с зажатой кнопкой."""
        for button in list(self._held):
            self._release_button(button)

    def _release_button(self, button: int) -> None:
        vks = self._held.pop(button, None)
        if vks:
            keys.release(vks)
