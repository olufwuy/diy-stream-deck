"""Иконка в трее: статус устройства и конфига, меню."""

import logging
import os
import subprocess
from pathlib import Path
from typing import Callable

import pystray
from PIL import Image, ImageDraw

log = logging.getLogger("tray")

# Цвета статусов — из docs/app-ui.md
COLOR_OK = "#5BD08A"        # подключено, конфиг в порядке
COLOR_WARN = "#F5B84B"      # подключено, но в config.json ошибка
COLOR_OFF = "#7D848E"       # нет связи с устройством
COLOR_CELLS = "#111214"


def make_icon(color: str) -> Image.Image:
    """Скруглённый «стримдек» цвета статуса с сеткой кнопок 2×4."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((2, 10, 61, 53), radius=9, fill=color)
    cell, gap, left, top = 10, 4, 8, 17
    for row in range(2):
        for col in range(4):
            x = left + col * (cell + gap)
            y = top + row * (cell + gap)
            draw.rounded_rectangle((x, y, x + cell, y + cell), radius=2, fill=COLOR_CELLS)
    return img


def open_in_editor(path: Path) -> None:
    """Открыть файл программой по умолчанию, а если для .json её нет — Блокнотом."""
    try:
        os.startfile(path)  # noqa: S606 — свой локальный файл
    except OSError:
        subprocess.Popen(["notepad.exe", str(path)])


class TrayApp:
    def __init__(self, *, get_port: Callable[[], str | None], get_config_error: Callable[[], str | None],
                 config_path: Path, log_path: Path,
                 on_reload: Callable[[], None], on_reconnect: Callable[[], None]):
        self._get_port = get_port
        self._get_config_error = get_config_error
        self._config_path = config_path
        self._log_path = log_path
        self._on_reload = on_reload
        self._on_reconnect = on_reconnect
        self._last_error: str | None = None
        self._icons = {c: make_icon(c) for c in (COLOR_OK, COLOR_WARN, COLOR_OFF)}

        menu = pystray.Menu(
            pystray.MenuItem(self._status_text, None, enabled=False),
            pystray.MenuItem("⚠ Ошибка в config.json — открыть", self._open_config,
                             visible=lambda item: self._get_config_error() is not None),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Открыть config.json", self._open_config, default=True),
            pystray.MenuItem("Перечитать конфиг", lambda: self._on_reload()),
            pystray.MenuItem("Переподключить устройство", lambda: self._on_reconnect()),
            pystray.MenuItem("Открыть лог", lambda: open_in_editor(self._log_path)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Выход", self._quit),
        )
        self._icon = pystray.Icon("diy-streamdeck", self._icons[COLOR_OFF], "DIY Stream Deck", menu)

    # --- вызывается из любых потоков ---

    def refresh(self) -> None:
        """Обновить цвет, подсказку и меню по текущему состоянию."""
        port, error = self._get_port(), self._get_config_error()
        if port is None:
            color, tip = COLOR_OFF, "нет связи с устройством"
        elif error:
            color, tip = COLOR_WARN, f"{port}, ошибка в config.json"
        else:
            color, tip = COLOR_OK, f"подключено, {port}"
        self._icon.icon = self._icons[color]
        self._icon.title = f"DIY Stream Deck — {tip}"[:127]   # лимит подсказки Windows
        self._icon.update_menu()

        if error and error != self._last_error:
            self.notify("Ошибка в config.json", error)
        self._last_error = error

    def notify(self, title: str, message: str) -> None:
        try:
            self._icon.notify(message[:255], title)
        except Exception:
            log.exception("Не удалось показать уведомление")

    # --- главный поток ---

    def run(self, on_ready: Callable[[], None]) -> None:
        """Показать иконку и блокировать до «Выход». on_ready вызывается, когда иконка уже видна."""
        def setup(icon: pystray.Icon) -> None:
            icon.visible = True
            self.refresh()
            try:
                on_ready()
            except Exception:
                log.exception("Ошибка при запуске")
                self.notify("DIY Stream Deck", "Ошибка при запуске — см. лог")
        self._icon.run(setup=setup)

    def _status_text(self, item) -> str:
        port = self._get_port()
        return f"Подключено: {port}" if port else "Нет связи — ищу Pico…"

    def _open_config(self) -> None:
        open_in_editor(self._config_path)

    def _quit(self) -> None:
        self._icon.stop()
