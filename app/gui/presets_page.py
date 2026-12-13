"""Раздел «Пресеты»: карточки с мини-раскладкой, «Включить», меню ⋯, новый пресет; справа — «Как переключать».

Макет — docs/design/source/3 · Пресеты.pdf, разметка — Presets.dc.html.
Порядок пресетов (по нему идёт «Следующий пресет») меняется пунктами меню ⋯ «Левее / Правее».
Импорт/экспорт и печать вставок — этап 6 и позже.
"""

from typing import Optional

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

import presets
from config import BUTTON_COUNT
from gui import icons, theme
from gui.describe import describe
from gui.preset_ops import PresetOps
from gui.widgets import Switch, keep_width
from i18n import tr

CARD_MIN_WIDTH = 220
CARD_MAX_WIDTH = 420
GRID_GAP = 14
PANEL_WIDTH = 360

MORE_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor">'
            '<circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/></svg>')
PLUS_SVG = icons.LINE.format('<path d="M12 5v14M5 12h14"/>')

STRIP_EMPTY = "#2A2E34"       # кнопка не назначена
STRIP_NO_COLOR = "#4A505A"    # назначена, но без цвета


def _label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    label = QLabel(text)
    if name:
        label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


def _menu(parent: QWidget):
    from PySide6.QtWidgets import QMenu
    menu = QMenu(parent)
    menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WA_TranslucentBackground)
    return menu


class MiniGrid(QWidget):
    """Мини-раскладка 2×4: плитки с полоской цвета."""

    PAD, GAP = 10, 6

    def __init__(self, strips: list[str]):
        super().__init__()
        self._strips = strips
        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)   # Fixed не даст вырасти выше sizeHint
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        tile = (width - 2 * self.PAD - 3 * self.GAP) / 4
        return int(2 * self.PAD + 2 * tile + self.GAP)

    def sizeHint(self) -> QSize:
        return QSize(200, self.heightForWidth(200))

    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.BG_SIDEBAR))
        p.drawRoundedRect(QRectF(self.rect()), 10, 10)
        tile = (self.width() - 2 * self.PAD - 3 * self.GAP) / 4
        for i, strip in enumerate(self._strips):
            row, col = divmod(i, 4)
            rect = QRectF(self.PAD + col * (tile + self.GAP), self.PAD + row * (tile + self.GAP), tile, tile)
            p.setPen(QPen(QColor("#262A2F"), 1))
            p.setBrush(QColor(theme.BG_SELECTED))
            p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(strip))
            p.drawRoundedRect(QRectF(rect.center().x() - 6, rect.bottom() - 7, 12, 2), 1, 1)
        p.end()


class PresetCard(QFrame):
    def __init__(self, page: "PresetsPage", data: dict, preset_id: str, active: bool, index: int, total: int):
        super().__init__()
        self.setObjectName("PresetCard")
        self.setProperty("active", active)
        self.setMinimumWidth(CARD_MIN_WIDTH)
        ops = page.ops
        name = presets.title(data, preset_id)

        dot = QLabel()
        dot.setFixedSize(10, 10)
        dot.setStyleSheet(f"background: {presets.color(data, preset_id) or theme.ACCENT}; border-radius: 5px;")
        more = QPushButton()
        more.setObjectName("MoreButton")
        more.setIcon(icons.icon_from_svg(MORE_SVG, 16))
        more.setIconSize(QSize(16, 16))
        more.setCursor(Qt.PointingHandCursor)
        more.setToolTip(tr("Preset actions"))

        def show_menu() -> None:
            menu = _menu(self)
            menu.addAction(tr("Name and color…"), lambda: ops.edit(page, preset_id))
            menu.addAction(tr("Duplicate"), lambda: ops.duplicate(preset_id, page))
            left = menu.addAction(tr("Move left"), lambda: ops.move(preset_id, -1, page))
            left.setEnabled(index > 0)
            right = menu.addAction(tr("Move right"), lambda: ops.move(preset_id, 1, page))
            right.setEnabled(index < total - 1)
            menu.addSeparator()
            delete = menu.addAction(tr("Delete…"), lambda: ops.delete(page, preset_id))
            delete.setEnabled(total > 1)
            menu.exec(more.mapToGlobal(more.rect().bottomLeft()))

        more.clicked.connect(show_menu)

        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(dot)
        title = _label(name, "PresetName")
        title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)   # длинное имя не раздувает карточку
        title.setToolTip(name)
        head.addWidget(title, 1)
        if active:
            head.addWidget(_label(tr("Active"), "ActiveChip"))
        head.addWidget(more)

        buttons = data["presets"].get(preset_id, {})
        views = [describe(n, buttons.get(str(n)), data) for n in range(1, BUTTON_COUNT + 1)]
        strips = [v.color or (STRIP_NO_COLOR if v.assigned else STRIP_EMPTY) for v in views]
        assigned = [v for v in views if v.assigned]
        categories = list(dict.fromkeys(v.category for v in assigned if v.category))
        meta = tr("{count} of {total} buttons", count=len(assigned), total=BUTTON_COUNT) + (" · " + ", ".join(categories) if categories else "")

        edit = QPushButton(tr("Edit"))
        edit.setObjectName("CardButton")
        edit.setCursor(Qt.PointingHandCursor)
        edit.setToolTip(tr("Open the buttons of this preset (the device does not switch)"))
        edit.clicked.connect(lambda: page.edit_requested.emit(preset_id))
        activate = QPushButton(tr("Active") if active else tr("Activate"))
        activate.setObjectName("ActivateButton")
        activate.setProperty("active", active)
        activate.setEnabled(not active)
        activate.setCursor(Qt.PointingHandCursor)
        activate.clicked.connect(lambda: ops.activate(preset_id, page))
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(edit, 1)
        row.addWidget(activate, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)
        layout.addLayout(head)
        layout.addWidget(MiniGrid(strips))
        layout.addWidget(_label(meta, "Caption", wrap=True))
        layout.addLayout(row)


class NewPresetCard(QPushButton):
    def __init__(self):
        super().__init__()
        self.setObjectName("NewPresetCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(CARD_MIN_WIDTH, 140)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        icon = QLabel()
        icon.setPixmap(icons.render_svg(PLUS_SVG, 22, theme.TEXT_2))
        icon.setAlignment(Qt.AlignCenter)
        layout = QVBoxLayout(self)
        layout.setSpacing(6)
        layout.addStretch()
        for widget in (icon, _label(tr("New preset"), "NewPresetTitle"), _label(tr("empty or a copy of the current one"), "Caption")):
            widget.setAttribute(Qt.WA_TransparentForMouseEvents)
            if isinstance(widget, QLabel):
                widget.setAlignment(Qt.AlignCenter)
            layout.addWidget(widget)
        layout.addStretch()


class WayCard(QFrame):
    """Способ переключения: название, описание, переключатель или пометка «позже»."""

    def __init__(self, name: str, desc: str, on: Optional[bool], badge: str = "", locked: str = ""):
        super().__init__()
        self.setObjectName("WayCard")
        text = QVBoxLayout()
        text.setSpacing(4)
        text.addWidget(_label(name, "WayName"))
        self._desc = _label(desc, "WayDesc", wrap=True)
        text.addWidget(self._desc)
        self._note = _label(name="Note", wrap=True)
        self._note.hide()
        text.addWidget(self._note)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 14, 14, 14)
        row.setSpacing(14)
        row.addLayout(text, 1)
        self._toggle: Optional[Switch] = None
        if on is not None:
            self._toggle = Switch(on)
            if locked:   # всегда включён: не кликается, подсказка при наведении
                self._toggle.setEnabled(False)
                self._toggle.setToolTip(locked)
            row.addWidget(self._toggle, 0, Qt.AlignTop)
        if badge:
            row.addWidget(_label(badge, "PickerSoon"), 0, Qt.AlignTop)

    @property
    def switch(self) -> Optional[Switch]:
        return self._toggle

    def set_state(self, on: bool, desc: str, note: str = "") -> None:
        if self._toggle:
            self._toggle.blockSignals(True)   # выставляем снаружи — без сигнала toggled
            self._toggle.setChecked(on)
            self._toggle.blockSignals(False)
        self._desc.setText(desc)
        self._desc.setVisible(bool(desc))
        self._note.setText(note)
        self._note.setVisible(bool(note))


class PresetsPage(QWidget):
    edit_requested = Signal(str)    # показать кнопки пресета на экране «Кнопки»
    hotkeys_toggled = Signal(bool)  # пользователь переключил «горячей клавишей на ПК»
    device_toggled = Signal(bool)   # ... «кнопкой на устройстве»

    def __init__(self, ops: PresetOps):
        super().__init__()
        self.ops = ops
        self._data: dict = {}
        self._cards: list[QWidget] = []
        self._columns = 0

        # --- шапка ---
        header = QWidget()
        header.setObjectName("PageHeader")
        header.setAttribute(Qt.WA_StyledBackground)
        header.setFixedHeight(77)
        self._new = QPushButton(tr("New preset"))
        self._new.setObjectName("PrimaryButton")
        self._new.setCursor(Qt.PointingHandCursor)
        self._new.clicked.connect(lambda: ops.create(self))
        head = QHBoxLayout(header)
        head.setContentsMargins(28, 18, 28, 18)
        head.addWidget(_label(tr("Presets"), "PageTitle"))
        head.addStretch()
        head.addWidget(self._new)

        # --- карточки ---
        self._banner = _label(name="Banner", wrap=True)
        self._banner.hide()
        self._grid = QGridLayout()
        self._grid.setSpacing(GRID_GAP)
        self._grid.setAlignment(Qt.AlignTop)
        list_panel = QWidget()
        list_panel.setObjectName("PresetsList")
        list_panel.setMaximumWidth(4 * CARD_MAX_WIDTH + 3 * GRID_GAP + 56)   # на очень широком окне карточки не растут
        lp = QVBoxLayout(list_panel)
        lp.setContentsMargins(28, 24, 28, 24)
        lp.setSpacing(12)
        lp.addWidget(self._banner)
        lp.addWidget(_label(tr("Card order is the order of switching with \"Next preset\". "
                               "Change it in the ⋯ menu on a card."), "Caption", wrap=True))
        lp.addLayout(self._grid)
        lp.addStretch(1)   # с весом: иначе растяжимая «Новый пресет» делит с ним свободную высоту
        self._scroll = QScrollArea()
        self._scroll.setObjectName("PresetsScroll")
        self._scroll.setWidget(list_panel)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        keep_width(self._scroll)

        # --- как переключать ---
        panel = QWidget()
        panel.setObjectName("Inspector")
        panel.setAttribute(Qt.WA_StyledBackground)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(24, 22, 24, 22)
        pl.setSpacing(16)
        intro = QVBoxLayout()
        intro.setSpacing(4)
        intro.addWidget(_label(tr("How to switch"), "PanelTitle"))
        intro.addWidget(_label(tr("Several ways can be enabled at once"), "Caption"))
        pl.addLayout(intro)
        pl.addWidget(WayCard(tr("From the app and tray"),
                             tr("Always available: the tabs in Buttons, Activate here and the tray menu"), True,
                             locked=tr("Always on")))
        self._device_way = WayCard(tr("With a device button"), "", False)
        pl.addWidget(self._device_way)
        self._device_way.switch.toggled.connect(self.device_toggled)
        self._has_preset_buttons = False
        self._device_desc = ""
        self._device_on = True
        self._hotkey_way = WayCard(tr("With a hotkey on the PC"), "", False)
        pl.addWidget(self._hotkey_way)
        self._hotkey_way.switch.toggled.connect(self.hotkeys_toggled)
        self.set_hotkeys_enabled(False)
        self.set_device_enabled(True)
        pl.addWidget(WayCard(tr("By active program"),
                             tr("The preset activates itself when the right program is open"), None, tr("later")))
        pl.addStretch()
        panel_scroll = QScrollArea()
        panel_scroll.setObjectName("InspectorScroll")
        panel_scroll.setWidget(panel)
        panel_scroll.setWidgetResizable(True)
        panel_scroll.setFrameShape(QFrame.NoFrame)
        panel_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        keep_width(panel_scroll)
        panel_scroll.setFixedWidth(PANEL_WIDTH)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self._scroll, 1)
        body.addWidget(panel_scroll)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addLayout(body, 1)

    def set_hotkeys_enabled(self, enabled: bool) -> None:
        self._hotkey_way.set_state(enabled, tr("Ctrl+Alt+1, 2, 3… in card order."))

    def set_device_enabled(self, enabled: bool) -> None:
        self._device_on = enabled
        self._refresh_device()

    def _refresh_device(self) -> None:
        note = "" if self._has_preset_buttons else tr("No button has a preset action yet - assign one on the Buttons page")
        self._device_way.set_state(self._device_on, self._device_desc, note)

    # --- данные ---

    def set_config(self, data: dict, error: Optional[str]) -> None:
        self._data = data
        editable = bool(presets.ids(data)) and not error
        self._new.setEnabled(editable)
        self._banner.setText(tr("config.json has an error. Fix the file and presets can be edited again.")
                             if error else "")
        self._banner.setVisible(bool(error))

        # «Кнопкой на устройстве»: какие кнопки переключают пресеты
        found = [(pid, number) for pid, buttons in data.get("presets", {}).items()
                 for number, button in buttons.items()
                 if isinstance(button, dict) and button.get("action") == "preset"]
        self._has_preset_buttons = bool(found)
        where = ", ".join(tr("\"{name}\", button {number}", name=presets.title(data, pid), number=number) for pid, number in found[:3])
        more = tr(" and {count} more", count=len(found) - 3) if len(found) > 3 else ""
        self._device_desc = tr("Assigned: {where}{more}", where=where, more=more) if found else ""
        self._refresh_device()

        for card in self._cards:
            card.hide()
            card.deleteLater()
        self._cards = []
        order = presets.ids(data)
        current = presets.active(data)
        for index, preset_id in enumerate(order):
            card = PresetCard(self, data, preset_id, preset_id == current, index, len(order))
            card.setEnabled(editable)
            self._cards.append(card)
        new_card = NewPresetCard()
        new_card.setEnabled(editable)
        new_card.clicked.connect(lambda: self.ops.create(self))
        self._cards.append(new_card)
        self._columns = 0
        self._reflow()

    # --- раскладка карточек по ширине ---

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # Ширина области прокрутки обновится уже после этого события — считаем колонки чуть позже.
        QTimer.singleShot(0, self._reflow)

    def _reflow(self) -> None:
        available = self._scroll.viewport().width() - 56   # поля 28 + 28
        columns = max(1, min(4, (available + GRID_GAP) // (CARD_MIN_WIDTH + GRID_GAP)))
        if columns == self._columns and self._grid.count() == len(self._cards):
            return
        self._columns = columns
        while self._grid.count():
            self._grid.takeAt(0)
        for i, card in enumerate(self._cards):
            self._grid.addWidget(card, i // columns, i % columns)
        for c in range(4):
            self._grid.setColumnStretch(c, 1 if c < columns else 0)
