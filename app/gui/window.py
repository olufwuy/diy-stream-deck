"""Главное окно: боковое меню, карточка статуса устройства и разделы.

Этап 1 — только каркас: разделы пока пустые, с подписью, на каком этапе появятся.
Макет — docs/design/source/1 · Кнопки — редактор раскладки.pdf (левая колонка и шапка).
"""

from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QByteArray, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QCloseEvent, QMouseEvent, QShowEvent
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from gui import icons, theme, winframe
from i18n import tr
from gui.tray_icon import status_text

SIDEBAR_WIDTH = 210


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    stage: int
    description: str


SECTIONS = [
    Section("buttons", "Buttons", 2,
            "Device preview 2×4, button selection and the settings panel: label, action, backlight color."),
    Section("presets", "Presets", 4,
            "Preset cards: create, rename, delete, activate. Switching from the tray."),
    Section("macros", "Macros", 7,
            "Step chains: keys, text, pauses, for the Macro action."),
    Section("integrations", "Integrations", 8,
            "OBS, Windows media sessions, app audio, Discord, DonationAlerts."),
    Section("device", "Device", 5,
            "Board and COM port, reconnect, button test with an event log."),
    Section("settings", "Settings", 6,
            "Autostart, close to tray, notifications, config.json path, export and import."),
]   # английские исходники: tr() при построении окна


class StatusCard(QFrame):
    """Карточка внизу бокового меню: «● Подключено / Pico · COM5». Клик — раздел «Устройство»."""

    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("StatusCard")
        self.setCursor(Qt.PointingHandCursor)
        self._dot = QLabel()
        self._dot.setFixedSize(8, 8)
        self._title = QLabel()
        self._title.setObjectName("StatusTitle")
        self._detail = QLabel()
        self._detail.setObjectName("StatusDetail")

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(self._dot)
        top.addWidget(self._title)
        top.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(4)
        layout.addLayout(top)
        layout.addWidget(self._detail)
        self.set_state(None, None)

    def set_state(self, port: Optional[str], config_error: Optional[str]) -> None:
        color, _ = status_text(port, config_error)
        self._dot.setStyleSheet(f"background: {color}; border-radius: 4px;")
        if port is None:
            self._title.setText(tr("No connection"))
            self._detail.setText(tr("Looking for Pico…"))
        else:
            self._title.setText(tr("Error in config.json") if config_error else tr("Connected"))
            self._detail.setText(f"Pico · {port}")
        self.setToolTip(config_error or "")

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class PlaceholderPage(QWidget):
    """Пустой раздел: шапка с заголовком и подпись «появится на этапе N»."""

    def __init__(self, section: Section):
        super().__init__()
        header = QWidget()
        header.setObjectName("PageHeader")
        header.setAttribute(Qt.WA_StyledBackground)
        title = QLabel(tr(section.title))
        title.setObjectName("PageTitle")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(28, 18, 28, 18)
        header_layout.addWidget(title)
        header_layout.addStretch()
        header.setFixedHeight(77)   # как в макете: 30 px вкладки + 2×18 отступы + рамка

        icon = QLabel()
        icon.setPixmap(icons.render_svg(icons.ICONS[section.key], 40, theme.TEXT_3))
        icon.setAlignment(Qt.AlignCenter)
        heading = QLabel(tr("The {title} section is empty for now", title=tr(section.title)))
        heading.setObjectName("PlaceholderTitle")
        heading.setAlignment(Qt.AlignCenter)
        text = QLabel(tr(section.description))
        text.setObjectName("PlaceholderText")
        text.setAlignment(Qt.AlignCenter)
        text.setWordWrap(True)
        # Центрирующий layout не учитывает перенос строк — задаём размер явно, иначе видна одна строка.
        text.setFixedWidth(420)
        text.setMinimumHeight(text.heightForWidth(420))
        stage = QLabel(tr("stage {stage}", stage=section.stage))
        stage.setObjectName("PlaceholderStage")

        body = QVBoxLayout()
        body.setSpacing(12)
        body.addStretch()
        body.addWidget(icon, 0, Qt.AlignCenter)
        body.addWidget(heading, 0, Qt.AlignCenter)
        body.addWidget(text, 0, Qt.AlignCenter)
        body.addWidget(stage, 0, Qt.AlignCenter)
        body.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addLayout(body, 1)


class MainWindow(QMainWindow):
    hidden_to_tray = Signal()   # окно закрыли крестиком — оно ушло в трей
    quit_requested = Signal()   # крестик при выключенном «Закрывать в трей» — выйти из программы

    def __init__(self):
        super().__init__()
        self.setWindowTitle(tr("DIY Stream Deck"))
        self.setWindowIcon(icons.logo_icon())
        self.setMinimumSize(960, 640)
        self.quitting = False   # True — закрываемся по-настоящему, а не в трей
        self.close_to_tray = True   # настройка «Закрывать в трей»
        self._styled = False

        # --- боковое меню ---
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setAttribute(Qt.WA_StyledBackground)
        sidebar.setFixedWidth(SIDEBAR_WIDTH)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(12, 16, 12, 16)
        side.setSpacing(2)

        self._stack = QStackedWidget()
        self._nav = QButtonGroup(self)
        self._nav.setExclusive(True)
        self._index: dict[str, int] = {}
        for i, section in enumerate(SECTIONS):
            button = QPushButton("   " + tr(section.title))   # пробелы — отступ 12 px от иконки, как в макете
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setIcon(icons.icon(section.key))
            button.setIconSize(QSize(18, 18))
            self._nav.addButton(button, i)
            side.addWidget(button)
            self._stack.addWidget(PlaceholderPage(section))
            self._index[section.key] = i
        self._nav.idClicked.connect(self._stack.setCurrentIndex)

        side.addStretch()
        self.status_card = StatusCard()
        self.status_card.clicked.connect(lambda: self.show_section("device"))
        side.addWidget(self.status_card)

        # --- всё вместе ---
        root = QWidget()
        root.setObjectName("Root")
        root.setAttribute(Qt.WA_StyledBackground)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(sidebar)
        layout.addWidget(self._stack, 1)
        self.setCentralWidget(root)

        self.show_section("buttons")
        self._restore_geometry()

    # --- публичное ---

    def show_section(self, key: str) -> None:
        index = self._index[key]
        self._nav.button(index).setChecked(True)
        self._stack.setCurrentIndex(index)

    def set_page(self, key: str, page: QWidget) -> None:
        """Заменить пустой раздел настоящим."""
        index = self._index[key]
        old = self._stack.widget(index)
        current = self._stack.currentIndex()
        self._stack.insertWidget(index, page)
        self._stack.removeWidget(old)
        old.deleteLater()
        self._stack.setCurrentIndex(current)

    def set_status(self, port: Optional[str], config_error: Optional[str]) -> None:
        self.status_card.set_state(port, config_error)

    def bring_to_front(self) -> None:
        """Показать окно из трея / по повторному запуску."""
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    # --- события окна ---

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._styled:   # HWND уже создан — красим системный заголовок под макет
            winframe.style_title_bar(int(self.winId()), theme.BG_SIDEBAR, theme.TEXT_2, theme.DIVIDER)
            self._styled = True

    def closeEvent(self, event: QCloseEvent) -> None:
        self._save_geometry()
        if self.quitting:
            event.accept()
            return
        if not self.close_to_tray:
            event.ignore()
            self.quit_requested.emit()   # main.py выйдет как из меню трея
            return
        # Крестик — свернуть в трей: программа продолжает обслуживать кнопки.
        event.ignore()
        self.hide()
        self.hidden_to_tray.emit()

    # --- положение окна между запусками ---

    def _save_geometry(self) -> None:
        QSettings().setValue("window/geometry", self.saveGeometry())

    def _restore_geometry(self) -> None:
        geometry = QSettings().value("window/geometry")
        if isinstance(geometry, QByteArray) and self.restoreGeometry(geometry):
            return
        self.resize(1280, 820)
