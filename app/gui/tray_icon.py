"""Иконка в трее (QSystemTrayIcon): статус устройства и конфига, меню, уведомления.

Макет — docs/design/source/8 · Меню в трее и уведомления.pdf.
Быстрая смена пресета в меню появится на этапе 4.
"""

import logging
import os
import subprocess
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QSystemTrayIcon, QVBoxLayout, QWidget, QWidgetAction

from gui import icons, theme

log = logging.getLogger("gui")


def open_in_editor(path: Path) -> None:
    """Открыть файл программой по умолчанию, а если для .json её нет — Блокнотом."""
    try:
        os.startfile(path)  # noqa: S606 — свой локальный файл
    except OSError:
        subprocess.Popen(["notepad.exe", str(path)])


def status_text(port: Optional[str], config_error: Optional[str]) -> tuple[str, str]:
    """(цвет, текст) статуса — общий для трея и карточки в боковом меню."""
    if port is None:
        return theme.TEXT_3, "Нет связи — ищу Pico…"
    if config_error:
        return theme.WARN, f"Ошибка в config.json · {port}"
    return theme.OK, f"Подключено · {port}"


class _Header(QWidget):
    """Шапка меню: «Стримдек» и строка статуса с цветной точкой."""

    def __init__(self):
        super().__init__()
        self.setObjectName("TrayHeader")
        title = QLabel("Стримдек")
        title.setObjectName("TrayHeaderTitle")
        self._dot = QLabel()
        self._dot.setFixedSize(8, 8)
        self._status = QLabel()
        self._status.setObjectName("TrayHeaderStatus")

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self._dot)
        row.addWidget(self._status)
        row.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(2)
        layout.addWidget(title)
        layout.addLayout(row)

    def set_status(self, color: str, text: str) -> None:
        self._dot.setStyleSheet(f"background: {color}; border-radius: 4px;")
        self._status.setText(text)


class TrayIcon(QObject):
    open_requested = Signal()
    reconnect_requested = Signal()
    quit_requested = Signal()

    def __init__(self, config_path: Path, log_path: Path):
        super().__init__()
        self._config_path = config_path
        self._log_path = log_path
        self._last_error: Optional[str] = None
        self._icons = {c: QIcon(icons.tray_pixmap(c)) for c in (theme.OK, theme.WARN, theme.TEXT_3)}

        self._menu = QMenu()
        self._menu.setMinimumWidth(280)
        # Без этого за скруглёнными углами (border-radius в QSS) видны квадратные края.
        self._menu.setWindowFlags(self._menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self._menu.setAttribute(Qt.WA_TranslucentBackground)
        self._header = _Header()
        header_action = QWidgetAction(self._menu)
        header_action.setDefaultWidget(self._header)
        header_action.setEnabled(False)
        self._menu.addAction(header_action)
        self._menu.addSeparator()

        self._error_action = self._menu.addAction("Ошибка в config.json — открыть", self.open_config)
        self._error_action.setVisible(False)
        open_action = self._menu.addAction("Открыть настройку", self.open_requested.emit)
        font = open_action.font()
        font.setBold(True)
        open_action.setFont(font)
        self._menu.addAction("Переподключить устройство", self.reconnect_requested.emit)
        self._menu.addSeparator()
        self._menu.addAction("Открыть config.json", self.open_config)
        self._menu.addAction("Открыть лог", lambda: open_in_editor(self._log_path))
        self._menu.addSeparator()
        quit_action: QAction = self._menu.addAction("Выход", self.quit_requested.emit)
        quit_action.setMenuRole(QAction.QuitRole)

        self._tray = QSystemTrayIcon(self._icons[theme.TEXT_3])
        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_activated)

    def show(self) -> None:
        self._tray.show()

    def hide(self) -> None:
        self._tray.hide()

    def update_state(self, port: Optional[str], config_error: Optional[str]) -> None:
        color, text = status_text(port, config_error)
        self._tray.setIcon(self._icons[color])
        self._tray.setToolTip(f"Стримдек — {text}"[:127])   # лимит подсказки Windows
        self._header.set_status(color, text)
        self._error_action.setVisible(config_error is not None)

        if config_error and config_error != self._last_error:
            self.notify("Ошибка в config.json", config_error, QSystemTrayIcon.Warning)
        self._last_error = config_error

    def notify(self, title: str, message: str, kind=QSystemTrayIcon.Information) -> None:
        if self._tray.isVisible() and self._tray.supportsMessages():
            self._tray.showMessage(title, message[:255], kind, 5000)

    def open_config(self) -> None:
        open_in_editor(self._config_path)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        # Левый клик или двойной клик — открыть окно; правый — меню (Qt покажет сам).
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.open_requested.emit()
