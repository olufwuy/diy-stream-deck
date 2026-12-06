"""Раздел «Интеграции»: подключение к OBS. Остальным (медиа, звук, Discord) настройки не нужны.

Из макета (docs/design/source/4 · Интеграции.pdf) пока только то, что настраивается; сделано в стиле
«Настроек». Значения сохраняются в settings.json при уходе из поля.
"""

from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from gui.widgets import SpinBox
from i18n import tr
from settings import Settings

CONTENT_MAX_WIDTH = 640


def _label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    label = QLabel(text)
    if name:
        label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


class IntegrationsPage(QWidget):
    check_finished = Signal(bool, str)     # приходит из потока OBS

    def __init__(self, settings: Settings, check_obs: Callable[[Callable[[bool, str], None]], None]):
        """check_obs(callback) — ObsController.check."""
        super().__init__()
        self._settings = settings
        self._check_obs = check_obs

        header = QWidget()
        header.setObjectName("PageHeader")
        header.setAttribute(Qt.WA_StyledBackground)
        header.setFixedHeight(77)
        head = QHBoxLayout(header)
        head.setContentsMargins(28, 18, 28, 18)
        head.addWidget(_label(tr("Integrations"), "PageTitle"))
        head.addStretch()

        self.host = QLineEdit(str(settings.get("obs_host")))
        self.host.editingFinished.connect(self._save)
        self.port = SpinBox()
        self.port.setRange(1, 65535)
        port = settings.get("obs_port")
        self.port.setValue(port if isinstance(port, int) else 4455)
        self.port.editingFinished.connect(self._save)
        self.password = QLineEdit(str(settings.get("obs_password")))
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText(tr("WebSocket server password"))
        self.password.editingFinished.connect(self._save)

        self.button = QPushButton(tr("Test connection"))
        self.button.setObjectName("DialogButton")
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.clicked.connect(self._check)
        self.status = _label(name="Note", wrap=True)
        self.check_finished.connect(self._show_result)

        card = QFrame()
        card.setObjectName("WayCard")
        box = QVBoxLayout(card)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(8)
        box.addWidget(_label("OBS Studio", "SettingName"))
        box.addWidget(_label(tr("In OBS: Tools → WebSocket Server Settings → enable the server. "
                             "The port and password are there too (Show Connect Info)."), "SettingDesc", wrap=True))
        for title, field in ((tr("Address"), self.host), (tr("Port"), self.port), (tr("Password"), self.password)):
            box.addSpacing(6)
            box.addWidget(_label(title, "FieldLabel"))
            box.addWidget(field)
        box.addSpacing(10)
        box.addWidget(self.button, 0, Qt.AlignLeft)
        box.addWidget(self.status)
        card.setMaximumWidth(CONTENT_MAX_WIDTH)

        body = QVBoxLayout()
        body.setContentsMargins(28, 24, 28, 24)
        body.addWidget(card)
        body.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addLayout(body, 1)

    def _save(self) -> None:
        values = {"obs_host": self.host.text().strip() or "127.0.0.1", "obs_port": self.port.value(),
                  "obs_password": self.password.text()}
        for key, value in values.items():
            if self._settings.get(key) != value:
                self._settings.set(key, value)

    def _check(self) -> None:
        self._save()
        self.button.setEnabled(False)
        self.status.setText(tr("Checking…"))
        self._check_obs(self.check_finished.emit)

    def _show_result(self, ok: bool, text: str) -> None:
        self.button.setEnabled(True)
        self.status.setText(("✓ " if ok else "✕ ") + text)
