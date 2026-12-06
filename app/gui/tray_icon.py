"""Иконка в трее (QSystemTrayIcon): статус устройства и конфига, меню, уведомления.

Макет — docs/design/source/8 · Меню в трее и уведомления.pdf.
Раздел «Пресет» — быстрая смена: точка цвета пресета, галочка у включённого.
"""

import logging
import os
import subprocess
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QSystemTrayIcon, QVBoxLayout, QWidget, QWidgetAction

from gui import icons, theme
from i18n import tr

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
        return theme.TEXT_3, tr("No connection, looking for Pico…")
    if config_error:
        return theme.WARN, tr("Error in config.json · {port}", port=port)
    return theme.OK, tr("Connected · {port}", port=port)


class _Header(QWidget):
    """Шапка меню: «Стримдек» и строка статуса с цветной точкой."""

    def __init__(self):
        super().__init__()
        self.setObjectName("TrayHeader")
        title = QLabel(tr("DIY Stream Deck"))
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
    preset_chosen = Signal(str)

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

        self._preset_actions: list[QAction] = []
        self._preset_group = QActionGroup(self)
        self._preset_group.setExclusive(True)
        self._error_action = self._menu.addAction(tr("Error in config.json, open it"), self.open_config)
        self._error_action.setVisible(False)
        open_action = self._menu.addAction(tr("Open settings"), self.open_requested.emit)
        font = open_action.font()
        font.setBold(True)
        open_action.setFont(font)
        self._menu.addAction(tr("Reconnect device"), self.reconnect_requested.emit)
        self._menu.addSeparator()
        self._menu.addAction(tr("Open config.json"), self.open_config)
        self._menu.addAction(tr("Open log"), lambda: open_in_editor(self._log_path))
        self._menu.addSeparator()
        quit_action: QAction = self._menu.addAction(tr("Quit"), self.quit_requested.emit)
        quit_action.setMenuRole(QAction.QuitRole)

        self._tray = QSystemTrayIcon(self._icons[theme.TEXT_3])
        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_activated)

    def show(self) -> None:
        self._tray.show()

    def hide(self) -> None:
        self._tray.hide()

    def set_presets(self, items: list[tuple[str, str, Optional[str]]], active: Optional[str],
                    enabled: bool = True) -> None:
        """items — (id, имя, цвет) по порядку; active — включённый."""
        for action in self._preset_actions:
            self._menu.removeAction(action)
            self._preset_group.removeAction(action)
            action.deleteLater()
        self._preset_actions = []
        if not items:
            return
        new: list[QAction] = []
        caption = QAction(tr("Preset"), self._menu)
        caption.setEnabled(False)
        new.append(caption)
        for preset_id, name, color in items:
            # Галочка справа, как в макете: при иконке Qt свою отметку не рисует; «\t» — правая колонка.
            is_active = preset_id == active
            action = QAction(QIcon(_dot_pixmap(color or theme.ACCENT)), f"{name}\t✓" if is_active else name,
                             self._menu)
            action.setCheckable(True)
            action.setChecked(is_active)
            if is_active:
                font = action.font()
                font.setBold(True)
                action.setFont(font)
            action.setEnabled(enabled)
            action.triggered.connect(lambda _=False, pid=preset_id: self.preset_chosen.emit(pid))
            self._preset_group.addAction(action)
            new.append(action)
        separator = QAction(self._menu)
        separator.setSeparator(True)
        new.append(separator)
        for action in new:
            self._menu.insertAction(self._error_action, action)
        self._preset_actions = new

    def update_state(self, port: Optional[str], config_error: Optional[str]) -> None:
        color, text = status_text(port, config_error)
        self._tray.setIcon(self._icons[color])
        self._tray.setToolTip(f"{tr('DIY Stream Deck')} — {text}"[:127])   # лимит подсказки Windows
        self._header.set_status(color, text)
        self._error_action.setVisible(config_error is not None)

        if config_error and config_error != self._last_error:
            self.notify(tr("Error in config.json"), config_error, QSystemTrayIcon.Warning)
        self._last_error = config_error

    notifications_enabled = True   # настройка «Уведомления»

    def notify(self, title: str, message: str, kind=QSystemTrayIcon.Information) -> None:
        if self.notifications_enabled and self._tray.isVisible() and self._tray.supportsMessages():
            self._tray.showMessage(title, message[:255], kind, 5000)

    def open_config(self) -> None:
        open_in_editor(self._config_path)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        # Левый клик или двойной клик — открыть окно; правый — меню (Qt покажет сам).
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.open_requested.emit()


def _dot_pixmap(color: str, size: int = 16, dot: int = 8) -> QPixmap:
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    offset = size - dot
    p.drawEllipse(offset, offset, dot * 2, dot * 2)
    p.end()
    pixmap.setDevicePixelRatio(2)
    return pixmap
