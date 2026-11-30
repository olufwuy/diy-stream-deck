"""Раздел «Кнопки»: вкладки пресетов, превью устройства 2×4 и панель выбранной кнопки.

Шаг 2a — только просмотр: данные берутся из config.json (ConfigStore.raw()), правка — в шаге 2b.
Макет — docs/design/source/1 · Кнопки — редактор раскладки.pdf, разметка — Main.dc.html.
"""

from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLayout, QLineEdit, QPushButton, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)

from config import BUTTON_COUNT
from gui import theme
from gui.describe import ButtonView, describe, preset_color, preset_title
from gui.device_grid import MAX_WIDTH, DeviceGrid

INSPECTOR_WIDTH = 360

MODE_NOTES = {
    "event": "Устройство сообщает о нажатии, действие выполняет программа на ПК.",
    "key": "Комбинация записывается в устройство: работает без программы, в играх и окнах администратора.",
}


def _clear(layout: QLayout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()          # deleteLater удалит не сразу — не даём старому мелькать под новым
            item.widget().deleteLater()
        elif item.layout():
            _clear(item.layout())


def _label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    label = QLabel(text)
    if name:
        label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


def _dot(color: str, size: int = 6) -> QPixmap:
    scale = 3
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(0, 0, size * scale, size * scale)
    p.end()
    pixmap.setDevicePixelRatio(scale)
    return pixmap


def _centered(widget: QWidget, max_width: int = MAX_WIDTH) -> QHBoxLayout:
    """Строка, в которой widget тянется до max_width и стоит по центру."""
    widget.setMaximumWidth(max_width)
    widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    row = QHBoxLayout()
    row.addStretch()
    row.addWidget(widget, 100)
    row.addStretch()
    return row


class Swatch(QWidget):
    """Кружок цвета подсветки; выбранный — с белой обводкой."""

    def __init__(self, color: str):
        super().__init__()
        self.color = color
        self.checked = False
        self.setFixedSize(30, 30)

    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.checked:
            p.setPen(QPen(QColor(theme.TEXT), 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QRectF(1, 1, 28, 28))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.color) if self.isEnabled() or self.checked else QColor(self.color).darker(170))
        p.drawEllipse(QPointF(15, 15), 11, 11)
        p.end()


class Inspector(QWidget):
    """Правая панель: что делает выбранная кнопка."""

    open_config_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("Inspector")
        self.setAttribute(Qt.WA_StyledBackground)

        self._caption = _label(name="Caption")
        self._title = _label(name="InspectorTitle")
        self._title.setWordWrap(True)

        self._label_edit = QLineEdit()
        self._label_edit.setReadOnly(True)
        self._label_edit.setPlaceholderText("Без подписи")

        self._chip = _label(name="Chip")
        self._action = _label(name="ActionTitle", wrap=True)
        action_card = QFrame()
        action_card.setObjectName("ActionCard")
        card = QHBoxLayout(action_card)
        card.setContentsMargins(12, 10, 12, 10)
        card.setSpacing(10)
        card.addWidget(self._chip, 0, Qt.AlignVCenter)
        card.addWidget(self._action, 1)

        self._keycaps_box = QWidget()
        self._keycaps = QHBoxLayout(self._keycaps_box)
        self._keycaps.setContentsMargins(0, 0, 0, 0)
        self._keycaps.setSpacing(6)

        self._params_box = QFrame()
        self._params_box.setObjectName("Params")
        self._params = QVBoxLayout(self._params_box)
        self._params.setContentsMargins(0, 0, 0, 0)
        self._params.setSpacing(0)

        # Кто выполняет: «Устройство» станет доступно, когда в прошивке появится HID (режим key).
        segmented = QFrame()
        segmented.setObjectName("Segmented")
        seg = QHBoxLayout(segmented)
        seg.setContentsMargins(4, 4, 4, 4)
        seg.setSpacing(4)
        self._seg_key = QPushButton("Устройство")
        self._seg_event = QPushButton("Программа")
        for button in (self._seg_key, self._seg_event):
            button.setObjectName("Segment")
            button.setCheckable(True)
            button.setEnabled(False)
            seg.addWidget(button)
        self._seg_key.setToolTip("Появится, когда прошивка научится сама нажимать клавиши (HID)")
        self._mode_note = _label(name="Note", wrap=True)

        swatches = QHBoxLayout()
        swatches.setSpacing(4)
        self._swatches = [Swatch(c) for c in theme.LIGHT_COLORS]
        for swatch in self._swatches:
            swatch.setEnabled(False)
            swatches.addWidget(swatch)
        swatches.addStretch()
        self._light_note = _label(name="Note", wrap=True)

        edit_note = _label("Редактирование — следующий шаг (2b). Пока настройки меняются в config.json, "
                           "окно обновится само.", "Note", wrap=True)
        open_config = QPushButton("Открыть config.json")
        open_config.setObjectName("SecondaryButton")
        open_config.setCursor(Qt.PointingHandCursor)
        open_config.clicked.connect(self.open_config_requested.emit)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(18)
        head = QVBoxLayout()
        head.setSpacing(2)
        head.addWidget(self._caption)
        head.addWidget(self._title)
        layout.addLayout(head)
        layout.addLayout(self._field("Подпись", self._label_edit))
        layout.addLayout(self._field("Действие", action_card))
        layout.addWidget(self._keycaps_box)
        layout.addWidget(self._params_box)
        layout.addLayout(self._field("Кто выполняет", segmented, self._mode_note))
        layout.addLayout(self._field("Подсветка", swatches, self._light_note))
        layout.addStretch()
        layout.addWidget(edit_note)
        layout.addWidget(open_config)

    @staticmethod
    def _field(title: str, *items) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setSpacing(8)
        box.addWidget(_label(title, "FieldLabel"))
        for item in items:
            if isinstance(item, QLayout):
                box.addLayout(item)
            else:
                box.addWidget(item)
        return box

    def show_button(self, view: ButtonView) -> None:
        self._caption.setText(f"Кнопка {view.number}")
        self._title.setText(view.title)
        self._label_edit.setText(view.label)
        self._chip.setText(view.category or "—")
        self._chip.setVisible(view.assigned)
        self._action.setText(view.action)

        _clear(self._keycaps)
        for cap in view.keycaps:
            self._keycaps.addWidget(_label(cap, "Keycap"))
        self._keycaps.addStretch()
        self._keycaps_box.setVisible(bool(view.keycaps))

        _clear(self._params)
        for i, (name, value) in enumerate(view.params):
            row = QWidget()
            row.setObjectName("ParamRowLast" if i == len(view.params) - 1 else "ParamRow")
            row.setAttribute(Qt.WA_StyledBackground)
            row.setMinimumHeight(42)
            line = QHBoxLayout(row)
            line.setContentsMargins(12, 0, 12, 0)
            line.addWidget(_label(name, "ParamName"))
            line.addStretch()
            value_label = _label(value, "ParamValueMono" if name == "Клавиши" else "ParamValue")
            value_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            line.addWidget(value_label)
            self._params.addWidget(row)
        self._params_box.setVisible(bool(view.params))

        self._seg_key.setChecked(view.mode == "key")
        self._seg_event.setChecked(view.mode != "key")
        self._mode_note.setText(MODE_NOTES[view.mode] if view.assigned else "Кнопке не назначено действие.")

        for swatch in self._swatches:
            swatch.checked = swatch.color == view.color
            swatch.update()
        if view.color:
            self._light_note.setText("Цвет полоски на плитке. Светодиодов на макете v0 нет — "
                                     "подсветка устройства появится позже.")
        else:
            self._light_note.setText("Цвет не задан (поле \"color\" в config.json).")


class ButtonsPage(QWidget):
    open_config_requested = Signal()

    def __init__(self):
        super().__init__()
        self._views: list[ButtonView] = [ButtonView(n, assigned=False) for n in range(1, BUTTON_COUNT + 1)]
        self._selected = 1
        self._connected = False

        # --- шапка ---
        header = QWidget()
        header.setObjectName("PageHeader")
        header.setAttribute(Qt.WA_StyledBackground)
        header.setFixedHeight(77)
        self._tabs_box = QFrame()
        self._tabs_box.setObjectName("Tabs")
        self._tabs = QHBoxLayout(self._tabs_box)
        self._tabs.setContentsMargins(4, 4, 4, 4)
        self._tabs.setSpacing(4)
        self._config_icon = QLabel()
        self._config_status = _label(name="HeaderStatus")
        head = QHBoxLayout(header)
        head.setContentsMargins(28, 18, 28, 18)
        head.setSpacing(16)
        head.addWidget(_label("Кнопки", "PageTitle"))
        head.addWidget(self._tabs_box)
        head.addStretch()
        head.addWidget(self._config_icon)
        head.addWidget(self._config_status)

        # --- раскладка ---
        caption = QWidget()
        cap = QHBoxLayout(caption)
        cap.setContentsMargins(0, 0, 0, 0)
        self._preset_caption = _label(name="SectionCaption", wrap=True)   # в узком окне — в две строки
        self._device_caption = _label(name="SectionCaption")
        cap.addWidget(self._preset_caption, 1)
        cap.addWidget(self._device_caption, 0, Qt.AlignTop)

        self.grid = DeviceGrid()
        self.grid.selected.connect(self._select)

        hint = _label("Нажмите плитку, чтобы посмотреть настройку · нажатия на устройстве подсвечивают плитку",
                      "Hint", wrap=True)

        section = QVBoxLayout()
        section.setContentsMargins(28, 40, 28, 40)
        section.setSpacing(16)
        section.addStretch()
        section.addLayout(_centered(caption))
        grid_row = QHBoxLayout()
        grid_row.addWidget(self.grid)
        section.addLayout(grid_row)
        section.addLayout(_centered(hint))
        section.addStretch()

        self.inspector = Inspector()
        self.inspector.open_config_requested.connect(self.open_config_requested.emit)
        # В невысоком окне панель не влезает целиком — прокручиваем, а не сплющиваем.
        inspector_scroll = QScrollArea()
        inspector_scroll.setObjectName("InspectorScroll")
        inspector_scroll.setWidget(self.inspector)
        inspector_scroll.setWidgetResizable(True)
        inspector_scroll.setFrameShape(QFrame.NoFrame)
        inspector_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inspector_scroll.setFixedWidth(INSPECTOR_WIDTH)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addLayout(section, 1)
        body.addWidget(inspector_scroll)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addLayout(body, 1)

        self.set_config({}, None)
        self.set_connected(False)

    # --- данные извне ---

    def set_config(self, data: dict, error: Optional[str]) -> None:
        """data — ConfigStore.raw() (последний удачный конфиг), error — ConfigStore.error."""
        presets = data.get("presets") if isinstance(data.get("presets"), dict) else {}
        active = data.get("active_preset") or next(iter(presets), None)
        buttons = presets.get(active, {}) if active else {}

        self._views = [describe(n, buttons.get(str(n))) for n in range(1, BUTTON_COUNT + 1)]
        self.grid.set_views(self._views)
        self.inspector.show_button(self._views[self._selected - 1])

        _clear(self._tabs)
        for preset_id in presets:
            tab = QPushButton(preset_title(data, preset_id))
            tab.setObjectName("Tab")
            if preset_id == active:
                tab.setIcon(_dot(preset_color(data, preset_id) or theme.ACCENT))
                tab.setIconSize(QSize(6, 6))
                tab.setProperty("active", True)
            else:
                tab.setEnabled(False)
                tab.setToolTip("Переключение пресетов — этап 4")
            self._tabs.addWidget(tab)
        self._tabs_box.setVisible(bool(presets))

        if active:
            assigned = sum(v.assigned for v in self._views)
            self._preset_caption.setText(f"Пресет «{preset_title(data, active)}» · "
                                         f"назначено {assigned} из {BUTTON_COUNT}")
        else:
            self._preset_caption.setText("Конфиг не загружен")

        if error:
            self._config_icon.setPixmap(_dot(theme.WARN, 8))
            self._config_status.setText("Ошибка в config.json — работают прежние настройки" if presets
                                        else "Ошибка в config.json")
            self._config_status.setToolTip(error)
        else:
            self._config_icon.setPixmap(_dot(theme.OK, 8))
            self._config_status.setText("Работает по config.json")
            self._config_status.setToolTip("")

    def set_connected(self, connected: bool) -> None:
        self._connected = connected
        if not connected:
            self.grid.clear_pressed()
        self._device_caption.setText("Устройство подключено" if connected else "Нет связи")
        self._device_caption.setToolTip("" if connected else "Нажатия на устройстве не видны, пока нет связи")

    def on_button_event(self, number: int, pressed: bool) -> None:
        self.grid.set_pressed(number, pressed)

    # --- внутреннее ---

    def _select(self, number: int) -> None:
        self._selected = number
        self.inspector.show_button(self._views[number - 1])
