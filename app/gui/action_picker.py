"""Окно выбора действия: поиск, категории слева, действия справа, метка KEY.

Макет — docs/design/source/2 · Выбор действия.pdf, разметка — ActionPicker.dc.html.
Окно закрывает собой всё содержимое главного окна и затемняет его, карточка — по центру.
"""

from typing import Optional

from PySide6.QtCore import QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from gui import icons, theme
from gui.action_catalog import CATEGORIES, SPECS, ActionSpec, category_of

CARD_WIDTH, CARD_HEIGHT = 820, 600
BACKDROP = QColor(6, 7, 9, 188)

SEARCH_SVG = icons.LINE.format('<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>')
CLOSE_SVG = icons.LINE.format('<path d="M6 6l12 12M18 6 6 18"/>')


def _label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    label = QLabel(text)
    if name:
        label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


def _repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class ActionCard(QFrame):
    """Строка действия справа: название, описание, метки KEY / «скоро»."""

    clicked = Signal(str)
    double_clicked = Signal(str)

    def __init__(self, spec: ActionSpec, category_name: str = ""):
        super().__init__()
        self.spec = spec
        self.setObjectName("PickerAction")
        self.setProperty("selected", False)
        self.setProperty("disabled", not spec.available)
        self.setCursor(Qt.PointingHandCursor if spec.available else Qt.ArrowCursor)

        desc = spec.desc or "Без параметров"
        if category_name:   # в результатах поиска — откуда действие
            desc = f"{category_name} · {desc}"
        text = QVBoxLayout()
        text.setSpacing(3)
        text.addWidget(_label(spec.name, "PickerActionName"))
        text.addWidget(_label(desc, "PickerActionDesc", wrap=True))

        row = QHBoxLayout(self)
        row.setContentsMargins(14, 12, 14, 12)
        row.setSpacing(14)
        row.addLayout(text, 1)
        if not spec.available:
            row.addWidget(_label(spec.stage, "PickerSoon"), 0, Qt.AlignVCenter)
        if spec.key:
            row.addWidget(_label("KEY", "KeyBadge"), 0, Qt.AlignVCenter)
        if not spec.available:
            self.setToolTip(f"Появится: {spec.stage}")

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        _repolish(self)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self.spec.available:
            self.clicked.emit(self.spec.id)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self.spec.available:
            self.double_clicked.emit(self.spec.id)


class ActionPicker(QDialog):
    """Модальное окно. После exec() == Accepted выбранное действие — в chosen."""

    def __init__(self, parent: QWidget, subtitle: str, current: Optional[str]):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        self.chosen: Optional[str] = current if current in SPECS else None
        self._category = category_of(self.chosen).id if self.chosen else CATEGORIES[0].id
        self._cards: list[ActionCard] = []

        # Затемнение — на всю клиентскую область главного окна.
        window = parent.window()
        central = window.centralWidget() if hasattr(window, "centralWidget") else window
        top_left = central.mapToGlobal(central.rect().topLeft())
        self.setGeometry(QRect(top_left, central.size()))

        # --- карточка ---
        card = QFrame(self)
        card.setObjectName("PickerCard")
        self._card = card

        title = _label("Выбор действия", "PickerTitle")
        sub = _label(subtitle, "Caption")
        close = QPushButton()
        close.setObjectName("PickerClose")
        close.setIcon(icons.icon_from_svg(CLOSE_SVG, 18))
        close.setIconSize(QSize(18, 18))
        close.setCursor(Qt.PointingHandCursor)
        close.setToolTip("Закрыть (Esc)")
        close.clicked.connect(self.reject)
        head_text = QVBoxLayout()
        head_text.setSpacing(2)
        head_text.addWidget(title)
        head_text.addWidget(sub)
        head = QWidget()
        head.setObjectName("PickerSection")
        head_row = QHBoxLayout(head)
        head_row.setContentsMargins(20, 18, 20, 18)
        head_row.addLayout(head_text, 1)
        head_row.addWidget(close)

        self._search = QLineEdit()
        self._search.setObjectName("PickerSearch")
        self._search.setPlaceholderText("Поиск: Spotify, Alt+Tab, медиаклавиша…")
        self._search.addAction(icons.icon_from_svg(SEARCH_SVG, 16, theme.TEXT_3), QLineEdit.LeadingPosition)
        self._search.textChanged.connect(self._render_actions)
        search_box = QWidget()
        search_box.setObjectName("PickerSection")
        sb = QVBoxLayout(search_box)
        sb.setContentsMargins(20, 14, 20, 14)
        sb.addWidget(self._search)

        # категории
        cats = QWidget()
        cats.setObjectName("PickerCats")
        cats.setFixedWidth(210)
        cats_layout = QVBoxLayout(cats)
        cats_layout.setContentsMargins(10, 10, 10, 10)
        cats_layout.setSpacing(2)
        self._cat_buttons: dict[str, QPushButton] = {}
        self._cat_names: dict[str, QLabel] = {}
        for cat in CATEGORIES:
            button = QPushButton()
            button.setObjectName("PickerCat")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            inner = QHBoxLayout(button)
            inner.setContentsMargins(12, 0, 12, 0)
            name = _label(cat.name, "PickerCatName")
            name.setAttribute(Qt.WA_TransparentForMouseEvents)
            count = _label(str(len(cat.actions)), "PickerCatCount")
            count.setAttribute(Qt.WA_TransparentForMouseEvents)
            inner.addWidget(name)
            inner.addStretch()
            inner.addWidget(count)
            button.clicked.connect(lambda _=False, c=cat.id: self._pick_category(c))
            cats_layout.addWidget(button)
            self._cat_buttons[cat.id] = button
            self._cat_names[cat.id] = name
        cats_layout.addStretch()

        # действия
        self._hint = _label(name="PickerHint", wrap=True)
        self._actions_box = QWidget()
        self._actions = QVBoxLayout(self._actions_box)
        self._actions.setContentsMargins(0, 0, 0, 0)
        self._actions.setSpacing(8)
        actions_panel = QWidget()
        actions_panel.setObjectName("PickerPanel")
        actions_panel.setAttribute(Qt.WA_StyledBackground)
        ap = QVBoxLayout(actions_panel)
        ap.setContentsMargins(16, 14, 16, 14)
        ap.setSpacing(8)
        ap.addWidget(self._hint)
        ap.addWidget(self._actions_box)
        ap.addStretch()
        scroll = QScrollArea()
        scroll.setObjectName("PickerScroll")
        scroll.setWidget(actions_panel)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        middle = QHBoxLayout()
        middle.setContentsMargins(0, 0, 0, 0)
        middle.setSpacing(0)
        middle.addWidget(cats)
        middle.addWidget(scroll, 1)

        # низ
        legend = QHBoxLayout()
        legend.setSpacing(6)
        legend.addWidget(_label("KEY", "KeyBadge"), 0, Qt.AlignVCenter)
        legend.addWidget(_label("будет записываться в устройство и работать без программы", "Caption"), 0,
                         Qt.AlignVCenter)
        cancel = QPushButton("Отмена")
        cancel.setObjectName("DialogButton")
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        self._ok = QPushButton("Выбрать")
        self._ok.setObjectName("PrimaryButton")
        self._ok.setCursor(Qt.PointingHandCursor)
        self._ok.clicked.connect(self._accept_current)
        foot = QWidget()
        foot.setObjectName("PickerFooter")
        fr = QHBoxLayout(foot)
        fr.setContentsMargins(20, 14, 20, 14)
        fr.setSpacing(12)
        fr.addLayout(legend)
        fr.addStretch()
        fr.addWidget(cancel)
        fr.addWidget(self._ok)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(head)
        layout.addWidget(search_box)
        layout.addLayout(middle, 1)
        layout.addWidget(foot)

        self._render_actions()
        self._search.setFocus()

    # --- геометрия и фон ---

    def resizeEvent(self, event) -> None:
        width = min(CARD_WIDTH, self.width() - 48)
        height = min(CARD_HEIGHT, self.height() - 48)
        self._card.setGeometry((self.width() - width) // 2, (self.height() - height) // 2, width, height)

    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), BACKDROP)
        p.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        # клик по затемнению мимо карточки — закрыть
        if not self._card.geometry().contains(event.position().toPoint()):
            self.reject()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._accept_current()
        elif event.key() in (Qt.Key_Down, Qt.Key_Up):
            self._move_selection(1 if event.key() == Qt.Key_Down else -1)
        else:
            super().keyPressEvent(event)   # Esc — reject

    # --- содержимое ---

    def _pick_category(self, category_id: str) -> None:
        self._category = category_id
        if self._search.text():
            self._search.clear()           # сам перерисует
        else:
            self._render_actions()

    def _render_actions(self) -> None:
        for card in self._cards:
            card.hide()
            card.deleteLater()
        self._cards.clear()

        query = self._search.text().strip().lower()
        if query:
            found = [(cat, spec) for cat in CATEGORIES for spec in cat.actions
                     if query in f"{cat.name} {spec.name} {spec.desc}".lower()]
            self._hint.setText(f"Найдено: {len(found)}" if found else "Ничего не нашлось")
            items = [(spec, cat.name) for cat, spec in found]
        else:
            cat = next(c for c in CATEGORIES if c.id == self._category)
            self._hint.setText(cat.hint)
            items = [(spec, "") for spec in cat.actions]

        for cat_id, button in self._cat_buttons.items():
            active = not query and cat_id == self._category
            button.setChecked(active)
            name = self._cat_names[cat_id]
            name.setProperty("active", active)   # стиль надписи не видит :checked кнопки-родителя
            _repolish(name)

        for spec, category_name in items:
            card = ActionCard(spec, category_name)
            card.clicked.connect(self._select)
            card.double_clicked.connect(self._accept)
            card.set_selected(spec.id == self.chosen)
            self._actions.addWidget(card)
            self._cards.append(card)
        self._update_ok()

    def _select(self, action_id: str) -> None:
        if not SPECS[action_id].available:
            return
        self.chosen = action_id
        for card in self._cards:
            card.set_selected(card.spec.id == action_id)
        self._update_ok()

    def _move_selection(self, step: int) -> None:
        available = [c.spec.id for c in self._cards if c.spec.available]
        if not available:
            return
        index = available.index(self.chosen) + step if self.chosen in available else 0
        self._select(available[max(0, min(len(available) - 1, index))])

    def _visible_choice(self) -> Optional[str]:
        visible = {c.spec.id for c in self._cards}
        return self.chosen if self.chosen in visible else None

    def _update_ok(self) -> None:
        self._ok.setEnabled(self._visible_choice() is not None)

    def _accept_current(self) -> None:
        if self._visible_choice():
            self.accept()

    def _accept(self, action_id: str) -> None:
        self.chosen = action_id
        self.accept()
