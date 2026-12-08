"""Главное окно: боковое меню, карточка статуса устройства и разделы.

Этап 1 — только каркас: разделы пока пустые, с подписью, на каком этапе появятся.
Макет — docs/design/source/1 · Кнопки — редактор раскладки.pdf (левая колонка и шапка).
"""

from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QByteArray, QPointF, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QCloseEvent, QColor, QFontMetrics, QPainter, QPen, QShowEvent
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from gui import icons, theme, winframe
from i18n import tr
from gui.tray_icon import status_text

SIDEBAR_WIDTH = 210
SIDEBAR_COLLAPSED_WIDTH = 64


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
    Section("settings", "Settings", 6,
            "Autostart, close to tray, notifications, config.json path, export and import."),
    Section("device", "Device", 5,
            "Board and COM port, reconnect, button test with an event log."),
]   # английские исходники: tr() при построении окна


class StatusCard(QPushButton):
    """Пункт «Устройство» внизу бокового меню: иконка с цветной точкой статуса + «Подключено · COM5».

    Член той же QButtonGroup, что и остальные пункты, выглядит как NavButton.
    """

    def __init__(self):
        super().__init__()
        self.setObjectName("StatusCard")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self._compact = False
        self._color = ""
        self._config_error = None
        self._hover = False
        self._icon_key = None
        self._full_detail = ""
        self._icon = QLabel()
        self._title = QLabel(tr("Device"))
        self._title.setObjectName("StatusTitle")
        self._detail = QLabel()
        self._detail.setObjectName("StatusDetail")
        for label in (self._icon, self._title, self._detail):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)

        texts = QVBoxLayout()
        texts.setSpacing(0)
        texts.setContentsMargins(0, 0, 0, 0)
        texts.addWidget(self._title)
        texts.addWidget(self._detail)
        self._texts = QWidget()
        self._texts.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._texts.setLayout(texts)

        layout = QHBoxLayout(self)
        # 11 px: в свёрнутом меню (кнопка 40 px) иконка 18 px по центру — и на том же месте в развёрнутом
        layout.setContentsMargins(11, 0, 11, 0)
        layout.addWidget(self._icon, 0, Qt.AlignLeft)
        layout.addWidget(self._texts, 1)
        self._layout = layout
        self.toggled.connect(lambda _: self._refresh_icon())
        self.set_state(None, None)
        self.set_compact(False)

    def is_compact(self) -> bool:
        return self._compact

    def set_compact(self, compact: bool) -> None:
        """Свёрнутое меню: только иконка с точкой (на том же месте), детали — в подсказке."""
        self._compact = compact
        self._texts.setVisible(not compact)
        self._layout.setSpacing(0 if compact else 12)
        self.setProperty("collapsed", compact)
        self.style().unpolish(self)
        self.style().polish(self)
        self._update_tooltip()

    def _update_tooltip(self) -> None:
        tip = f"{self._title.text()} · {self._full_detail}"
        if self._config_error:
            tip += "\n" + self._config_error
        self.setToolTip(tip)   # полный текст: в развёрнутом виде строка статуса может быть обрезана
        self.setAccessibleName(tip)

    def _elide_detail(self) -> None:
        width = (self.width() if self.width() > 0 else SIDEBAR_WIDTH - 24) - 12 * 2 - 18 - 12
        text = QFontMetrics(self._detail.font()).elidedText(self._full_detail, Qt.ElideRight, max(width, 0))
        self._detail.setText(text)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._elide_detail()

    def enterEvent(self, event) -> None:
        self._hover = True
        self._refresh_icon()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self._refresh_icon()
        super().leaveEvent(event)

    def _refresh_icon(self) -> None:
        """Иконка с точкой: обводка точки и цвет иконки — по состоянию (обычное / hover / выбрано)."""
        if self.isChecked():
            bg, fg = theme.BG_SELECTED, theme.TEXT
        elif self._hover:
            bg, fg = theme.BG_CARD, theme.TEXT
        else:
            bg, fg = theme.BG_SIDEBAR, theme.TEXT_2
        key = (self._color, bg, fg)
        if key == self._icon_key:
            return
        self._icon_key = key
        pixmap = icons.render_svg(icons.ICONS["device"], 18, fg)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(bg), 2))   # обводка цветом фона текущего состояния
        painter.setBrush(QColor(self._color))
        painter.drawEllipse(QPointF(15, 15), 3.5, 3.5)
        painter.end()
        self._icon.setPixmap(pixmap)

    def set_state(self, port: Optional[str], config_error: Optional[str]) -> None:
        self._color, _ = status_text(port, config_error)
        self._config_error = config_error
        self._refresh_icon()
        if port is None:
            self._full_detail = f"{tr('No connection')} · {tr('Looking for Pico…')}"
        else:
            self._full_detail = f"{tr('Error in config.json') if config_error else tr('Connected')} · {port}"
        self._elide_detail()
        self._update_tooltip()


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
        self._sidebar = sidebar
        self._collapsed = False

        self.sidebar_toggle = QPushButton()
        self.sidebar_toggle.setObjectName("SidebarToggle")
        self.sidebar_toggle.setCursor(Qt.PointingHandCursor)
        self.sidebar_toggle.setIcon(icons.icon("sidebar", color=theme.TEXT_3, active_color=theme.TEXT_2))
        self.sidebar_toggle.setIconSize(QSize(18, 18))
        self.sidebar_toggle.setFixedSize(40, 32)
        self.sidebar_toggle.clicked.connect(lambda: self.set_sidebar_collapsed(not self._collapsed))
        side.addWidget(self.sidebar_toggle, 0, Qt.AlignLeft)
        side.addSpacing(6)

        self._stack = QStackedWidget()
        self._nav = QButtonGroup(self)
        self._nav.setExclusive(True)
        self._index: dict[str, int] = {}
        self._nav_buttons: list[tuple[QPushButton, str]] = []
        self.status_card = StatusCard()
        for i, section in enumerate(SECTIONS):
            if section.key == "settings":
                side.addStretch()   # «Настройки» и «Устройство» — внизу
            if section.key == "device":
                button = self.status_card
            else:
                button = QPushButton("   " + tr(section.title))   # пробелы — отступ 12 px от иконки, как в макете
                button.setObjectName("NavButton")
                button.setCheckable(True)
                button.setCursor(Qt.PointingHandCursor)
                button.setIcon(icons.icon(section.key))
                button.setIconSize(QSize(18, 18))
                self._nav_buttons.append((button, tr(section.title)))
            self._nav.addButton(button, i)
            side.addWidget(button)
            self._stack.addWidget(PlaceholderPage(section))
            self._index[section.key] = i
        self._nav.idClicked.connect(self._stack.setCurrentIndex)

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
        self.set_sidebar_collapsed(self._load_sidebar_collapsed(), save=False)

    # --- публичное ---

    def show_section(self, key: str) -> None:
        index = self._index[key]
        self._nav.button(index).setChecked(True)
        self._stack.setCurrentIndex(index)

    def sidebar_collapsed(self) -> bool:
        return self._collapsed

    def set_sidebar_collapsed(self, collapsed: bool, save: bool = True) -> None:
        """Свернуть боковое меню до иконок / развернуть обратно (мгновенно, запоминается)."""
        collapsed = bool(collapsed)
        self._collapsed = collapsed
        self._sidebar.setFixedWidth(SIDEBAR_COLLAPSED_WIDTH if collapsed else SIDEBAR_WIDTH)
        for button, title in self._nav_buttons:
            # пробелы — отступ 12 px от иконки, как в макете
            button.setText("" if collapsed else "   " + title)
            button.setToolTip(title if collapsed else "")
            button.setAccessibleName(title if collapsed else "")
            button.setProperty("collapsed", collapsed)
            button.style().unpolish(button)
            button.style().polish(button)
        toggle_tip = tr("Expand menu") if collapsed else tr("Collapse menu")
        self.sidebar_toggle.setToolTip(toggle_tip)
        self.sidebar_toggle.setAccessibleName(toggle_tip)
        self.status_card.set_compact(collapsed)
        if save:
            QSettings().setValue("window/sidebar_collapsed", collapsed)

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

    @staticmethod
    def _load_sidebar_collapsed() -> bool:
        value = QSettings().value("window/sidebar_collapsed", False)
        if isinstance(value, str):
            return value.strip().lower() == "true"
        return bool(value)

    def _restore_geometry(self) -> None:
        geometry = QSettings().value("window/geometry")
        if isinstance(geometry, QByteArray) and self.restoreGeometry(geometry):
            return
        self.resize(1280, 820)
