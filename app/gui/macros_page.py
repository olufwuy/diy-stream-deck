"""Раздел «Макросы»: список макросов слева, редактор шагов справа.

Шаг — «Клавиши» (комбинация, можно записать с клавиатуры), «Текст» (печатается в любой раскладке)
или «Пауза» (мс). Изменения сохраняются сами (текст — через полсекунды после последнего символа);
шаг с ошибкой не сохраняется и подсвечивается. «Проверить» запускает макрос через 3 секунды —
чтобы успеть переключиться в нужное окно.

Макета для этого раздела нет — сделан в стиле остальных (docs/design/README.md). Логика — app/macros.py.
"""

import copy
import logging
from typing import Callable, Optional

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
                               QGraphicsDropShadowEffect, QScrollArea, QVBoxLayout, QWidget)

import keys
import macros
import presets
from config import MAX_DELAY_MS, ConfigError
from gui import icons, theme
from gui.key_recorder import KeyRecorder
from gui.widgets import SpinBox, keep_width
from i18n import get_language, tr

log = logging.getLogger("gui")

LIST_WIDTH = 300
EDITOR_MAX_WIDTH = 640
TYPING_SAVE_MS = 500
TEST_COUNTDOWN = 3



def step_title(kind: str) -> str:
    return {"keys": tr("Keys"), "text": tr("Text"), "delay": tr("Pause")}.get(kind, "?")


def new_step(kind: str) -> dict:
    return {"keys": {"type": "keys", "keys": "ctrl+v"},
            "text": {"type": "text", "text": tr("Text")},
            "delay": {"type": "delay", "ms": 200}}[kind]


CLOSE_SVG = icons.LINE.format('<path d="M6 6l12 12M18 6 6 18"/>')


GRIP_SIZE = QSize(16, 24)
GRIP_DOT = 2            # диаметр точки, px
GRIP_GAP = 5            # шаг между точками, px
SCROLL_EDGE = 40        # у края области (px) начинается автопрокрутка
SCROLL_STEP = 14
SCROLL_MS = 30
ANIM_MS = 150           # перестановка шагов и «посадка» карточки в гнездо; 0 — без анимации
SHADOW_BLUR = 24
SHADOW_DY = 6


def target_index(centers: list[float], edge: float, index: int, direction: int) -> int:
    """Куда сдвинуть перетаскиваемую карточку: centers — центры по Y всех карточек сверху вниз (как сейчас лежат),
    index — где перетаскиваемая сейчас, direction — куда движется (+1 вниз, -1 вверх, 0 — стоит), edge — передний
    край карточки по ходу движения (нижний при +1, верхний при -1). Карточка меняется с соседом, когда её
    передний край проходит середину соседа; краёв всегда достаточно, чтобы дойти до первого и последнего места."""
    if direction > 0:
        while index + 1 < len(centers) and edge > centers[index + 1]:
            index += 1
    elif direction < 0:
        while index > 0 and edge < centers[index - 1]:
            index -= 1
    return index


def _label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    label = QLabel(text)
    if name:
        label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


def _button(text: str, name: str = "DialogButton") -> QPushButton:
    button = QPushButton(text)
    button.setObjectName(name)
    button.setCursor(Qt.PointingHandCursor)
    return button


def _repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def plural(n: int, one: str, many: str, few: str = "") -> str:
    """Английский: one / many. Русский: one / few / many (few берётся из перевода — ru-ключ)."""
    if get_language() != "ru":
        return one if n == 1 else many
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


class StepGrip(QWidget):
    """Ручка перетаскивания шага (шесть точек). Мышь захвачена ручкой, пока кнопка нажата; Esc отменяет."""

    started = Signal()
    moved = Signal(float)
    finished = Signal(bool)

    def __init__(self):
        super().__init__()
        self.setObjectName("StepGrip")
        self.setFixedSize(GRIP_SIZE)
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip(tr("Drag to reorder (Alt+↑/↓)"))
        self._hover = False
        self._dragging = False

    def is_dragging(self) -> bool:
        return self._dragging

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(theme.TEXT_2 if self._hover or self._dragging else theme.TEXT_3))
        width = GRIP_GAP + GRIP_DOT
        height = 2 * GRIP_GAP + GRIP_DOT
        x0 = (self.width() - width) / 2
        y0 = (self.height() - height) / 2
        for col in range(2):
            for line in range(3):
                painter.drawEllipse(int(x0 + col * GRIP_GAP), int(y0 + line * GRIP_GAP), GRIP_DOT, GRIP_DOT)

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return
        self._dragging = True
        self.setCursor(Qt.ClosedHandCursor)
        self.grabMouse()
        self.grabKeyboard()
        self.update()
        self.started.emit()

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            self.moved.emit(event.globalPosition().y())

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging and event.button() == Qt.LeftButton:
            self._end(True)

    def keyPressEvent(self, event) -> None:
        if self._dragging and event.key() == Qt.Key_Escape:
            self._end(False)
        else:
            event.accept()

    def event(self, event) -> bool:
        if event.type() == QEvent.UngrabMouse and self._dragging:
            self._end(False)
        return super().event(event)

    def cancel(self) -> None:
        if self._dragging:
            self._end(False)

    def _end(self, commit: bool) -> None:
        self._dragging = False
        self.setCursor(Qt.OpenHandCursor)
        self.releaseMouse()
        self.releaseKeyboard()
        self.update()
        self.finished.emit(commit)


class StepRow(QFrame):
    """Один шаг макроса: номер, тип, кнопка ✕, ручка перетаскивания и поле значения."""

    changed = Signal(bool)       # True — правка текста/клавиш (сохранить с паузой), False — сразу
    move_requested = Signal(int)     # Alt+↑ / Alt+↓ в карточке
    remove_requested = Signal()
    drag_started = Signal()
    drag_moved = Signal(float)       # глобальная Y курсора
    drag_finished = Signal(bool)     # True — отпустили (сохранить), False — отменили (Esc, потеря захвата)

    def __init__(self, step: dict):
        super().__init__()
        self.setObjectName("StepRow")
        self.kind = step.get("type", "text")
        self._invalid = False

        self._number = _label(name="StepNumber")
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(self._number)
        head.addWidget(_label(step_title(self.kind), "Chip"))
        head.addStretch()
        head.addWidget(self._tool(CLOSE_SVG, tr("Delete step"), self.remove_requested.emit))
        self.grip = StepGrip()
        self.grip.started.connect(self.drag_started)
        self.grip.moved.connect(self.drag_moved)
        self.grip.finished.connect(self.drag_finished)
        head.addWidget(self.grip)
        for key, delta in (("Alt+Up", -1), ("Alt+Down", 1)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda d=delta: self.move_requested.emit(d))

        self._error = _label(name="FieldError")
        self._error.hide()
        body = QVBoxLayout()
        body.setSpacing(6)

        if self.kind == "keys":
            self._edit = QLineEdit(str(step.get("keys", "")))
            self._edit.setObjectName("MonoEdit")
            self._edit.setPlaceholderText("ctrl+shift+m")
            self._edit.textEdited.connect(lambda _: self._emit(True))
            self._recorder = KeyRecorder(self)
            self._record = _button("  " + tr("Record"), "RecordButton")
            self._record.setIcon(QIcon(icons.render_svg(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><circle cx="4" cy="4" r="3.5" '
                f'fill="{theme.ERROR}"/></svg>', 7)))
            self._record.setIconSize(QSize(7, 7))
            self._record.clicked.connect(self._toggle_record)
            self._recorder.active_changed.connect(self._on_recording)
            self._recorder.preview.connect(lambda t: self._record.setText(t or tr("Press…")))
            self._recorder.recorded.connect(self._on_recorded)
            row = QHBoxLayout()
            row.setSpacing(8)
            row.addWidget(self._edit, 1)
            row.addWidget(self._record)
            body.addLayout(row)
        elif self.kind == "text":
            self._edit = QPlainTextEdit(str(step.get("text", "")))
            self._edit.setObjectName("TextMacroEdit")
            self._edit.setFixedHeight(72)
            self._edit.setTabChangesFocus(True)
            self._edit.setPlaceholderText(tr("The text to be typed"))
            self._edit.textChanged.connect(lambda: self._emit(True))
            body.addWidget(self._edit)
        else:
            self._spin = SpinBox()
            self._spin.setObjectName("DelaySpin")
            self._spin.setRange(0, MAX_DELAY_MS)
            self._spin.setSingleStep(100)
            self._spin.setSuffix(tr(" ms"))
            self._spin.setValue(int(step.get("ms", 0)))
            self._spin.valueChanged.connect(lambda _: self._emit(True))
            row = QHBoxLayout()
            row.addWidget(self._spin)
            row.addStretch()
            body.addLayout(row)
        body.addWidget(self._error)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 10, 12)
        layout.setSpacing(8)
        layout.addLayout(head)
        layout.addLayout(body)

    def _tool(self, svg: str, tip: str, slot) -> QPushButton:
        button = QPushButton()
        button.setObjectName("StepTool")
        button.setIcon(icons.icon_from_svg(svg, 14))
        button.setIconSize(QSize(14, 14))
        button.setToolTip(tip)
        button.setCursor(Qt.PointingHandCursor)
        button.clicked.connect(slot)
        return button

    def set_position(self, index: int, total: int) -> None:
        self._number.setText(str(index + 1))

    def set_dragging(self, on: bool) -> None:
        self.setProperty("dragging", "true" if on else "false")
        _repolish(self)

    def value(self) -> Optional[dict]:
        """Шаг для config.json или None, если в нём ошибка (ошибка тут же показывается)."""
        error = None
        if self.kind == "keys":
            text = self._edit.text().strip()
            try:
                keys.parse_keys(text)
            except ValueError as exc:
                error = str(exc).capitalize()
            step = {"type": "keys", "keys": text}
        elif self.kind == "text":
            text = self._edit.toPlainText()
            if not text.strip():
                error = tr("Enter text")
            step = {"type": "text", "text": text}
        else:
            step = {"type": "delay", "ms": self._spin.value()}
        self._invalid = error is not None
        self._error.setText(error or "")
        self._error.setVisible(self._invalid)
        if self.kind in ("keys", "text"):
            self._edit.setProperty("invalid", self._invalid)
            _repolish(self._edit)
        return None if self._invalid else step

    def focus_value(self) -> None:
        if self.kind == "delay":
            self._spin.setFocus()
            self._spin.selectAll()
        else:
            self._edit.setFocus()
            self._edit.selectAll()

    def start_recording(self) -> None:
        if self.kind == "keys":
            self._recorder.start()

    def _emit(self, typing: bool) -> None:
        self.changed.emit(typing)

    def _toggle_record(self) -> None:
        if self._recorder.active:
            self._recorder.cancel()
        else:
            self._recorder.start()

    def _on_recording(self, active: bool) -> None:
        self._record.setProperty("recording", active)
        _repolish(self._record)
        self._record.setText(tr("Press…") if active else "  " + tr("Record"))

    def _on_recorded(self, text: str) -> None:
        self._edit.setText(text)
        self._emit(False)


class MacroItem(QPushButton):
    """Строка списка: название, сколько шагов, где используется."""

    def __init__(self, name: str, summary: str):
        super().__init__()
        self.setObjectName("MacroItem")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        title = _label(name, "MacroItemTitle")
        sub = _label(summary, "MacroItemSub")
        for widget in (title, sub):
            widget.setAttribute(Qt.WA_TransparentForMouseEvents)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(2)
        layout.addWidget(title)
        layout.addWidget(sub)

    def sizeHint(self) -> QSize:
        # QPushButton считает размер по своему тексту и не видит вложенные подписи — строка сжималась в полоску.
        return self.layout().sizeHint()


class MacrosPage(QWidget):
    run_requested = Signal(str)        # «Проверить»: выполнить макрос (id) — main.py отдаёт его MacroWorker

    def __init__(self, update: Callable[[Callable[[dict], None]], None]):
        """update — ConfigStore.update (атомарное изменение конфига)."""
        super().__init__()
        self._update = update
        self._data: dict = {}
        self._error: Optional[str] = None
        self._selected: Optional[str] = None
        self._rows: list[StepRow] = []
        self._drag_row: Optional[StepRow] = None
        self._holder: Optional[QFrame] = None          # гнездо на месте перетаскиваемой карточки
        self._drag_last_top = 0                        # прошлая верхняя граница карточки — по ней направление
        self._grab_dy = 0                              # смещение точки захвата от верха карточки
        self._anims: dict = {}                         # анимации сдвига соседей: виджет -> анимация
        self._settle_row: Optional[StepRow] = None     # карточка, едущая в гнездо после отпускания
        self._settle_anim: Optional[QPropertyAnimation] = None
        self._instant = False
        self._drag_start_order: list[StepRow] = []
        self._drag_y = 0.0
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setInterval(SCROLL_MS)
        self._scroll_timer.timeout.connect(self._autoscroll)
        self._sent_steps: Optional[list] = None   # что мы сами последним записали — своё сохранение не перерисовываем
        self._pending = False
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self.flush)
        self._countdown = 0
        self._countdown_timer = QTimer(self)
        self._countdown_timer.timeout.connect(self._tick)

        # --- шапка ---
        header = QWidget()
        header.setObjectName("PageHeader")
        header.setAttribute(Qt.WA_StyledBackground)
        header.setFixedHeight(77)
        self._new = _button(tr("New macro"), "PrimaryButton")
        self._new.clicked.connect(self._create)
        head = QHBoxLayout(header)
        head.setContentsMargins(28, 18, 28, 18)
        head.addWidget(_label(tr("Macros"), "PageTitle"))
        head.addStretch()
        head.addWidget(self._new)

        # --- список ---
        self._list = QVBoxLayout()
        self._list.setSpacing(4)
        list_panel = QWidget()
        list_panel.setObjectName("MacroList")
        list_panel.setAttribute(Qt.WA_StyledBackground)
        lp = QVBoxLayout(list_panel)
        lp.setContentsMargins(12, 16, 12, 16)
        lp.addLayout(self._list)
        lp.addStretch()
        list_scroll = QScrollArea()
        list_scroll.setObjectName("MacroListScroll")
        list_scroll.setWidget(list_panel)
        list_scroll.setWidgetResizable(True)
        list_scroll.setFrameShape(QFrame.NoFrame)
        list_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        keep_width(list_scroll)
        list_scroll.setFixedWidth(LIST_WIDTH)

        # --- редактор ---
        self._banner = _label(name="Banner", wrap=True)
        self._banner.hide()
        self._name = QLineEdit()
        self._name.setPlaceholderText(tr("Macro name"))
        self._name.textEdited.connect(self._on_name_edited)
        self._name.editingFinished.connect(self.flush)
        self._usage = _label(name="Note", wrap=True)
        self._steps = QVBoxLayout()
        self._steps.setSpacing(8)
        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        for kind, text in (("keys", "+ " + tr("Keys")), ("text", "+ " + tr("Text")), ("delay", "+ " + tr("Pause"))):
            b = _button(text)
            b.clicked.connect(lambda _=False, k=kind: self._add_step(k))
            add_row.addWidget(b)
        add_row.addStretch()
        self._test = _button(tr("Test"), "SecondaryButton")
        self._test.setToolTip(tr("Run the macro in 3 seconds, so you have time to switch to the right window"))
        self._test.clicked.connect(self._start_test)
        self._test_note = _label(name="Note", wrap=True)
        duplicate = _button(tr("Duplicate"), "LinkButton")
        duplicate.clicked.connect(self._duplicate)
        delete = _button(tr("Delete macro"), "DangerLink")
        delete.clicked.connect(self._delete)
        bottom = QHBoxLayout()
        bottom.addWidget(self._test)
        bottom.addStretch()
        bottom.addWidget(duplicate)
        bottom.addWidget(delete)

        editor = QWidget()
        editor.setMaximumWidth(EDITOR_MAX_WIDTH)
        ed = QVBoxLayout(editor)
        ed.setContentsMargins(0, 0, 0, 0)
        ed.setSpacing(14)
        ed.addWidget(self._banner)
        ed.addWidget(_label(tr("Name"), "FieldLabel"))
        ed.addWidget(self._name)
        ed.addWidget(self._usage)
        ed.addWidget(_label(tr("Steps run in order"), "FieldLabel"))
        ed.addLayout(self._steps)
        ed.addLayout(add_row)
        ed.addSpacing(6)
        ed.addLayout(bottom)
        ed.addWidget(self._test_note)
        self._editor = editor

        self._empty = QWidget()
        em = QVBoxLayout(self._empty)
        em.addStretch()
        em.addWidget(_label(tr("No macros yet"), "PlaceholderTitle"), 0, Qt.AlignCenter)
        text = _label(tr("A macro is a chain of steps: press keys, type text, wait. "
                         "You can assign it to a button with the \"Macro\" action."), "PlaceholderText", wrap=True)
        text.setAlignment(Qt.AlignCenter)
        text.setFixedWidth(380)
        text.setMinimumHeight(text.heightForWidth(380))
        em.addWidget(text, 0, Qt.AlignCenter)
        create = _button(tr("Create macro"), "PrimaryButton")
        create.clicked.connect(self._create)
        em.addWidget(create, 0, Qt.AlignCenter)
        em.addStretch()

        content = QWidget()
        content.setObjectName("PresetsList")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(28, 24, 28, 24)
        cl.addWidget(editor)
        cl.addWidget(self._empty, 1)
        cl.addStretch()
        editor_scroll = QScrollArea()
        editor_scroll.setObjectName("PresetsScroll")
        editor_scroll.setWidget(content)
        self._editor_scroll = editor_scroll
        editor_scroll.setWidgetResizable(True)
        editor_scroll.setFrameShape(QFrame.NoFrame)
        editor_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        keep_width(editor_scroll)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(list_scroll)
        body.addWidget(editor_scroll, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addLayout(body, 1)

        self.set_config({}, None)

    # --- данные извне ---

    def set_config(self, data: dict, error: Optional[str]) -> None:
        self._data = data
        self._error = error
        if error:
            self._cancel_drag()
        all_ids = macros.ids(data)
        if self._selected not in all_ids:
            self._selected = all_ids[0] if all_ids else None
            self._sent_steps = None
            self._drop_pending()
        self._rebuild_list()

        has = self._selected is not None
        self._editor.setVisible(has)
        self._empty.setVisible(not has)
        self._new.setEnabled(not error)
        self._banner.setText(tr("config.json has an error. Fix the file and macros can be edited again.")
                             if error else "")
        self._banner.setVisible(bool(error))
        self._editor.setEnabled(not error)
        if not has:
            return

        # Шаги перерисовываем, только если в файле не то, что мы сами записали (выбрали другой макрос
        # или config.json поменяли снаружи) — иначе пропало бы недописанное в поле с ошибкой.
        steps = macros.steps(data, self._selected)
        if self._sent_steps is None or steps != self._sent_steps:
            self._drop_pending()          # снаружи поменяли, пока ждали паузы в наборе — побеждает файл
            self._build_steps(steps)
            self._sent_steps = copy.deepcopy(steps)
        if self._name.text() != macros.title(data, self._selected) and not self._name.hasFocus():
            self._name.setText(macros.title(data, self._selected))
        refs = macros.references(data, self._selected)
        if refs:
            where = ", ".join(tr("button {number} in \"{preset}\"", number=n, preset=presets.title(data, p)) for p, n in refs[:4])
            self._usage.setText(tr("Triggered by: {where}", where=where) + (tr(" and {count} more", count=len(refs) - 4) if len(refs) > 4 else ""))
        else:
            self._usage.setText(tr("Not assigned to a button yet. Give a button the \"Macro\" action."))

    def select(self, macro_id: str) -> None:
        if macro_id in macros.ids(self._data) and macro_id != self._selected:
            self.flush()
            self._selected = macro_id
            self._sent_steps = None
            self._name.setText(macros.title(self._data, macro_id))
            self.set_config(self._data, self._error)

    def flush(self) -> None:
        self._save_timer.stop()
        if self._pending:
            self._save()

    # --- список ---

    def _rebuild_list(self) -> None:
        while self._list.count():
            widget = self._list.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()
        for macro_id in macros.ids(self._data):
            steps = macros.steps(self._data, macro_id)
            refs = len(macros.references(self._data, macro_id))
            summary = f"{len(steps)} " + plural(len(steps), tr("step"), tr("steps"), tr("steps (2-4)"))
            summary += (f" · {refs} " + plural(refs, tr("button"), tr("buttons"), tr("buttons (2-4)"))
                        if refs else " · " + tr("not assigned"))
            item = MacroItem(macros.title(self._data, macro_id), summary)
            item.setChecked(macro_id == self._selected)
            item.clicked.connect(lambda _=False, mid=macro_id: self._on_item(mid))
            self._list.addWidget(item)

    def _on_item(self, macro_id: str) -> None:
        if macro_id == self._selected:
            self._rebuild_list()           # вернуть отметку выбранного
            return
        self.select(macro_id)

    # --- шаги ---

    def _build_steps(self, steps: list) -> None:
        self._cancel_drag()
        for row in self._rows:
            self._steps.removeWidget(row)
            row.hide()
            row.deleteLater()
        self._rows = []
        for step in steps:
            self._append_row(step)
        self._renumber()

    def _append_row(self, step: dict) -> StepRow:
        row = StepRow(step)
        row.changed.connect(self._on_step_changed)
        row.move_requested.connect(lambda delta, r=row: self._move(r, delta))
        row.remove_requested.connect(lambda r=row: self._remove(r))
        row.drag_started.connect(lambda r=row: self._drag_begin(r))
        row.drag_moved.connect(lambda y, r=row: self._drag_move(r, y))
        row.drag_finished.connect(lambda commit, r=row: self._drag_end(r, commit))
        self._rows.append(row)
        self._steps.addWidget(row)
        return row

    def _renumber(self) -> None:
        for i, row in enumerate(self._rows):
            row.set_position(i, len(self._rows))

    def _current_steps(self, valid_only: bool = True) -> Optional[list]:
        """Шаги из редактора; None — есть шаг с ошибкой (если valid_only)."""
        values = [row.value() for row in self._rows]
        if valid_only and any(v is None for v in values):
            return None
        return values

    def _add_step(self, kind: str) -> None:
        self._cancel_drag()
        row = self._append_row(new_step(kind))
        self._renumber()
        self._save_now()
        if kind == "keys":
            row.start_recording()
        else:
            row.focus_value()

    def _move(self, row: StepRow, delta: int) -> None:
        if self._drag_row is not None:
            return
        self._finish_all()
        index = self._rows.index(row)
        target = index + delta
        if not 0 <= target < len(self._rows):
            return

        def change() -> None:
            self._rows.insert(target, self._rows.pop(index))
            self._steps.removeWidget(row)
            self._steps.insertWidget(target, row)

        self._flip(change)
        self._renumber()
        self._save_now()

    # --- перетаскивание ---

    def _layout_widgets(self) -> list:
        return [self._steps.itemAt(i).widget() for i in range(self._steps.count()) if self._steps.itemAt(i).widget()]

    def _stop_anims(self) -> None:
        anims = list(self._anims.values())
        self._anims.clear()
        for anim in anims:
            anim.stop()

    def _animate(self, widget: QWidget, start: QPoint, end: QPoint, on_done=None) -> QPropertyAnimation:
        anim = QPropertyAnimation(widget, b"pos", widget)      # родитель — сам виджет: умрёт вместе с ним
        anim.setDuration(ANIM_MS)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.setStartValue(start)
        anim.setEndValue(end)
        if on_done:
            anim.finished.connect(on_done)
        anim.start(QPropertyAnimation.DeleteWhenStopped)
        return anim

    def _anim_done(self, widget: QWidget) -> None:
        """Сдвиг соседа закончился; когда закончились все — выровнять по layout (мог быть relayout посреди анимации)."""
        if self._anims.pop(widget, None) is not None and not self._anims:
            self._snap()

    def _flip(self, change: Callable[[], None]) -> None:
        """FLIP: запомнить позиции, переставить в layout, плавно довезти виджеты со старых мест на новые."""
        self._stop_anims()
        before = {w: w.pos() for w in self._layout_widgets()}
        change()
        self._steps.activate()
        if ANIM_MS <= 0 or self._instant or not self.isVisible():
            return
        for widget in self._layout_widgets():
            old = before.get(widget)
            new = widget.pos()
            if old is None or old == new:
                continue
            widget.move(old)
            self._anims[widget] = self._animate(widget, old, new, lambda w=widget: self._anim_done(w))

    def _snap(self) -> None:
        """Все виджеты списка — ровно на места, назначенные layout."""
        self._steps.activate()
        for i in range(self._steps.count()):
            item = self._steps.itemAt(i)
            widget = item.widget()
            if widget is not None and widget.geometry() != item.geometry():
                widget.setGeometry(item.geometry())

    def _drag_begin(self, row: StepRow) -> None:
        self._finish_all()                 # предыдущая «посадка» ещё едет — завершить сразу
        self.flush()                       # накопленный текст сохраняем с исходным порядком
        self._drag_row = row
        self._drag_start_order = list(self._rows)
        self._drag_y = float(row.grip.mapToGlobal(row.grip.rect().center()).y())
        self._drag_last_top = row.y()
        # карточка выходит из layout, на её месте — гнездо той же высоты
        holder = QFrame()
        holder.setObjectName("StepPlaceholder")
        holder.setFixedHeight(row.height())
        index = self._rows.index(row)
        self._steps.removeWidget(row)
        self._steps.insertWidget(index, holder)
        holder.setParent(row.parentWidget())
        self._holder = holder
        self._steps.activate()
        holder.show()
        self._grab_dy = row.parentWidget().mapFromGlobal(QPoint(0, int(self._drag_y))).y() - row.y()
        effect = QGraphicsDropShadowEffect(row)
        effect.setBlurRadius(SHADOW_BLUR)
        effect.setOffset(0, SHADOW_DY)
        effect.setColor(QColor(theme.DRAG_SHADOW))
        row.setGraphicsEffect(effect)
        row.set_dragging(True)
        row.raise_()
        self._scroll_timer.start()

    def _reorder(self, row: StepRow, index: int) -> None:
        """Гнездо и позиция карточки в _rows — на index; соседи плавно переезжают."""
        holder = self._holder

        def change() -> None:
            self._rows.insert(index, self._rows.pop(self._rows.index(row)))
            self._steps.removeWidget(holder)
            self._steps.insertWidget(index, holder)

        self._flip(change)
        self._renumber()

    def _drag_move(self, row: StepRow, global_y: float) -> None:
        if row is not self._drag_row or self._holder is None:
            return
        self._drag_y = global_y
        geo = self._steps.geometry()
        local = row.parentWidget().mapFromGlobal(QPoint(0, int(global_y))).y()
        top = max(geo.top(), min(local - self._grab_dy, geo.bottom() + 1 - row.height()))
        slot = self._steps.itemAt(self._steps.indexOf(self._holder)).geometry()      # X и ширина — по гнезду
        row.setGeometry(slot.x(), top, slot.width(), row.height())
        direction = (top > self._drag_last_top) - (top < self._drag_last_top)
        self._drag_last_top = top
        if len(self._rows) < 2 or direction == 0:
            return
        centers = [self._steps.itemAt(i).geometry().center().y() for i in range(self._steps.count())]
        index = self._rows.index(row)
        edge = top + row.height() if direction > 0 else top
        target = target_index(centers, edge, index, direction)
        if target != index:
            self._reorder(row, target)

    def _drag_end(self, row: StepRow, commit: bool) -> None:
        if row is not self._drag_row:
            return
        self._scroll_timer.stop()
        self._drag_row = None
        row.set_dragging(False)
        if not commit:
            self._reorder(row, self._drag_start_order.index(row))
        self._settle(row)
        if (commit and self._rows != self._drag_start_order) or self._pending:
            self._save_now()

    def _settle(self, row: StepRow) -> None:
        """Карточка едет в гнездо; по приезду встаёт в layout вместо него."""
        if ANIM_MS <= 0 or self._instant or not self.isVisible():
            self._finalize(row)
            return
        self._steps.activate()
        target = self._steps.itemAt(self._steps.indexOf(self._holder)).geometry().topLeft()
        self._settle_row = row
        self._settle_anim = self._animate(row, row.pos(), target, self._on_settled)

    def _on_settled(self) -> None:
        row = self._settle_row
        if row is not None:
            self._settle_row = None
            self._settle_anim = None
            self._finalize(row)

    def _finalize(self, row: StepRow) -> None:
        """Карточка — на место гнезда в layout, тень снята, гнездо удалено."""
        self._stop_anims()
        row.setGraphicsEffect(None)
        holder = self._holder
        self._holder = None
        if holder is not None:
            index = self._steps.indexOf(holder)
            self._steps.removeWidget(holder)
            holder.hide()
            holder.deleteLater()
            if index >= 0 and self._steps.indexOf(row) < 0:
                self._steps.insertWidget(index, row)
        self._snap()

    def _finish_all(self) -> None:
        """Мгновенно завершить «посадку» и сдвиги соседей."""
        row, anim = self._settle_row, self._settle_anim
        self._settle_row = self._settle_anim = None
        self._stop_anims()
        if anim is not None:
            anim.stop()
        if row is not None:
            self._finalize(row)
        elif self._holder is not None and self._drag_row is None:
            self._finalize_orphan()
        self._snap()

    def _finalize_orphan(self) -> None:
        holder = self._holder
        self._holder = None
        self._steps.removeWidget(holder)
        holder.hide()
        holder.deleteLater()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._cancel_drag()

    def _cancel_drag(self) -> None:
        """Перетаскивание и анимации — прекратить сразу, без плавности (скрытие, ошибка, перестройка, удаление)."""
        self._instant = True
        try:
            row = self._drag_row
            if row is not None:
                row.grip.cancel()
                if self._drag_row is row:        # ручка уже не держала мышь
                    self._drag_end(row, False)
            self._finish_all()
        finally:
            self._instant = False

    def _autoscroll(self) -> None:
        if self._drag_row is None:
            return
        area = self._editor_scroll
        top = area.viewport().mapToGlobal(area.viewport().rect().topLeft()).y()
        bottom = top + area.viewport().height()
        bar = area.verticalScrollBar()
        if self._drag_y < top + SCROLL_EDGE:
            bar.setValue(bar.value() - SCROLL_STEP)
        elif self._drag_y > bottom - SCROLL_EDGE:
            bar.setValue(bar.value() + SCROLL_STEP)
        else:
            return
        self._drag_move(self._drag_row, self._drag_y)

    def _remove(self, row: StepRow) -> None:
        self._cancel_drag()
        self._rows.remove(row)
        self._steps.removeWidget(row)
        row.hide()
        row.deleteLater()
        self._renumber()
        self._save_now()

    def _on_step_changed(self, typing: bool) -> None:
        if typing:
            self._pending = True
            self._save_timer.start(TYPING_SAVE_MS)
        else:
            self._save_now()

    def _on_name_edited(self, text: str) -> None:
        if text.strip():
            self._pending = True
            self._save_timer.start(TYPING_SAVE_MS)

    # --- сохранение ---

    def _drop_pending(self) -> None:
        self._pending = False
        self._save_timer.stop()

    def _save_now(self) -> None:
        self._save_timer.stop()
        self._save()

    def _save(self) -> None:
        if self._drag_row is not None:
            self._pending = True           # посреди перетаскивания порядок промежуточный — запишем после
            return
        self._pending = False
        macro_id = self._selected
        if macro_id is None or self._error:
            return
        steps = self._current_steps()
        name = self._name.text().strip()
        if steps is None:
            return                         # шаг с ошибкой — не сохраняем, он подсвечен

        def mutate(data: dict) -> None:
            macros.set_steps(data, macro_id, steps)
            if name:
                macros.rename(data, macro_id, name)

        self._sent_steps = copy.deepcopy(steps)
        self._apply(mutate)

    def _apply(self, mutate: Callable[[dict], None]) -> bool:
        try:
            self._update(mutate)
        except (ConfigError, OSError, KeyError) as exc:
            log.error("Макросы: не сохранено: %s", exc)
            self._test_note.setText(tr("Not saved: {error}", error=exc))
            return False
        return True

    # --- макросы целиком ---

    def _create(self) -> None:
        self.flush()
        created: list[str] = []
        if self._apply(lambda d: created.append(macros.create(d))):
            self.select(created[0])
            self._name.setFocus()
            self._name.selectAll()

    def _duplicate(self) -> None:
        if not self._selected:
            return
        self.flush()
        created: list[str] = []
        source = self._selected
        if self._apply(lambda d: created.append(macros.duplicate(d, source))):
            self.select(created[0])

    def _delete(self) -> None:
        macro_id = self._selected
        if not macro_id:
            return
        name = macros.title(self._data, macro_id)
        refs = macros.references(self._data, macro_id)
        text = tr("Delete macro \"{name}\"?", name=name)
        if refs:
            text += "\n\n" + tr("Buttons that run it will become empty ({count}).", count=len(refs))
        box = QMessageBox(QMessageBox.Question, tr("Delete macro"), text, QMessageBox.Yes | QMessageBox.Cancel, self)
        box.button(QMessageBox.Yes).setText(tr("Delete"))
        box.button(QMessageBox.Cancel).setText(tr("Cancel"))
        box.setDefaultButton(QMessageBox.Cancel)
        if box.exec() != QMessageBox.Yes:
            return
        self._drop_pending()
        self._apply(lambda d: macros.delete(d, macro_id))

    # --- «Проверить» ---

    def _start_test(self) -> None:
        self.flush()
        if self._current_steps() is None:
            self._test_note.setText(tr("Fix the step with an error first."))
            return
        self._countdown = TEST_COUNTDOWN
        self._test.setEnabled(False)
        self._tick_text()
        self._countdown_timer.start(1000)

    def _tick(self) -> None:
        self._countdown -= 1
        if self._countdown > 0:
            self._tick_text()
            return
        self._countdown_timer.stop()
        self._test.setEnabled(True)
        self._test_note.setText(tr("Running…"))
        if self._selected:
            self.run_requested.emit(self._selected)

    def _tick_text(self) -> None:
        self._test_note.setText(tr("In {seconds}… switch to the window where the macro should run.", seconds=self._countdown))
