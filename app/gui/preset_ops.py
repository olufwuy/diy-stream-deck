"""Действия над пресетами для всего интерфейса: создать, изменить имя и цвет, дублировать, удалить,
сдвинуть, включить. Ими пользуются раздел «Пресеты», вкладки на «Кнопках» и меню трея.

Все изменения — через ConfigStore.update (атомарно), сама логика — в app/presets.py.
"""

import logging
from typing import Callable, Optional

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget, QFrame

import presets
from config import ConfigError
from gui import icons, theme
from gui.widgets import ModalOverlay, Swatch
from i18n import tr

log = logging.getLogger("gui")

CLOSE_SVG = icons.LINE.format('<path d="M6 6l12 12M18 6 6 18"/>')


def _label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    label = QLabel(text)
    if name:
        label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


class PresetDialog(ModalOverlay):
    """Имя, цвет и (для нового) «пустой / копия текущего». После exec(): name, color, copy_current."""

    def __init__(self, parent: QWidget, title: str, name: str, color: str, ok_text: str,
                 copy_source: Optional[str] = None):
        super().__init__(parent, QSize(440, 0))
        self.name, self.color, self.copy_current = name, color, False

        close = QPushButton()
        close.setObjectName("PickerClose")
        close.setIcon(icons.icon_from_svg(CLOSE_SVG, 18))
        close.setIconSize(QSize(18, 18))
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(self.reject)
        head = QHBoxLayout()
        head.addWidget(_label(title, "PickerTitle"), 1)
        head.addWidget(close)

        self._name = QLineEdit(name)
        self._name.setMaxLength(presets.PRESET_NAME_MAX)
        self.shown = self._name.text().strip()   # что реально оказалось в поле (длинное имя обрезано)
        self._name.setPlaceholderText(tr("For example, Stream"))
        self._name.selectAll()
        self._name.textChanged.connect(self._update_ok)
        self._name_error = _label(tr("Enter a name"), "FieldError")
        self._name_error.hide()

        swatches = QHBoxLayout()
        swatches.setSpacing(4)
        self._swatches = [Swatch(c) for c in theme.LIGHT_COLORS]
        for swatch in self._swatches:
            swatch.set_checked(swatch.color == color)
            swatch.clicked.connect(self._pick_color)
            swatches.addWidget(swatch)
        swatches.addStretch()

        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(22, 18, 22, 20)
        layout.setSpacing(16)
        layout.addLayout(head)
        layout.addLayout(self._field(tr("Name"), self._name, self._name_error))
        layout.addLayout(self._field(tr("Color"), swatches))

        if copy_source is not None:   # новый пресет: пустой или копия
            segmented = QFrame()
            segmented.setObjectName("Segmented")
            seg = QHBoxLayout(segmented)
            seg.setContentsMargins(4, 4, 4, 4)
            seg.setSpacing(4)
            self._empty = QPushButton(tr("Empty preset"))
            self._copy = QPushButton(tr("Copy of \"{name}\"", name=copy_source))
            for button in (self._empty, self._copy):
                button.setObjectName("SegmentLive")
                button.setCheckable(True)
                button.setAutoExclusive(True)
                button.setCursor(Qt.PointingHandCursor)
                seg.addWidget(button)
            self._empty.setChecked(True)
            layout.addLayout(self._field(tr("Start from"), segmented))
        else:
            self._copy = None

        cancel = QPushButton(tr("Cancel"))
        cancel.setObjectName("DialogButton")
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        self._ok = QPushButton(ok_text)
        self._ok.setObjectName("PrimaryButton")
        self._ok.setCursor(Qt.PointingHandCursor)
        self._ok.clicked.connect(self._submit)
        foot = QHBoxLayout()
        foot.addStretch()
        foot.addWidget(cancel)
        foot.addWidget(self._ok)
        layout.addSpacing(4)
        layout.addLayout(foot)

        self._name.setFocus()

    @staticmethod
    def _field(title: str, *items) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setSpacing(8)
        box.addWidget(_label(title, "FieldLabel"))
        for item in items:
            box.addLayout(item) if isinstance(item, QHBoxLayout) else box.addWidget(item)
        return box

    def _pick_color(self, color: str) -> None:
        self.color = color
        for swatch in self._swatches:
            swatch.set_checked(swatch.color == color)

    def _update_ok(self) -> None:
        self._name_error.setVisible(not self._name.text().strip())

    def _submit(self) -> None:
        if not self._name.text().strip():
            self._name_error.show()
            self._name.setFocus()
            return
        self.name = self._name.text().strip()
        self.copy_current = bool(self._copy and self._copy.isChecked())
        self.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._submit()
        else:
            super().keyPressEvent(event)


class PresetOps(QObject):
    created = Signal(str)        # id нового пресета — «Кнопки» сразу его покажут

    def __init__(self, update: Callable[[Callable[[dict], None]], None], get_data: Callable[[], dict]):
        """update — ConfigStore.update; get_data — ConfigStore.raw."""
        super().__init__()
        self._update = update
        self._get_data = get_data

    # --- без окон ---

    def activate(self, preset_id: str, parent: Optional[QWidget] = None) -> bool:
        return self._apply(lambda data: presets.set_active(data, preset_id), parent)

    def move(self, preset_id: str, delta: int, parent: Optional[QWidget] = None) -> bool:
        return self._apply(lambda data: presets.move(data, preset_id, delta), parent)

    def duplicate(self, preset_id: str, parent: Optional[QWidget] = None) -> Optional[str]:
        data = self._get_data()
        name = tr("{name} (copy)", name=presets.title(data, preset_id, True))
        return self._create(name, presets.color(data, preset_id), preset_id, parent)

    # --- с окнами ---

    def create(self, parent: QWidget) -> Optional[str]:
        data = self._get_data()
        current = presets.active(data)
        dialog = PresetDialog(parent, tr("New preset"), "", presets.next_color(data), tr("Create"),
                              copy_source=presets.title(data, current) if current else None)
        if not dialog.exec():
            return None
        return self._create(dialog.name, dialog.color, current if dialog.copy_current else None, parent)

    def edit(self, parent: QWidget, preset_id: str) -> bool:
        data = self._get_data()
        full = presets.title(data, preset_id, True)
        name = full
        dialog = PresetDialog(parent, tr("Preset \"{name}\"", name=name), name,
                              presets.color(data, preset_id) or theme.ACCENT, tr("Save"))
        if not dialog.exec():
            return False
        new_name = full if dialog.name == dialog.shown else dialog.name   # имя не трогали - не обрезаем старое
        return self._apply(lambda d: presets.update_meta(d, preset_id, new_name, dialog.color), parent)

    def delete(self, parent: QWidget, preset_id: str) -> bool:
        data = self._get_data()
        if len(presets.ids(data)) < 2:
            return False
        name = presets.title(data, preset_id, True)
        count = len(data["presets"].get(preset_id, {}))
        text = tr("Delete preset \"{name}\"?", name=name)
        if count:
            text += "\n\n" + tr("The settings of its buttons ({count}) will be deleted with it.", count=count)
        refs = presets.references(data, preset_id)
        if refs:
            text += "\n" + tr("\"Switch to {name}\" buttons in other presets will be cleared ({count}).",
                              name=name, count=len(refs))
        box = QMessageBox(QMessageBox.Question, tr("Delete preset"), text, QMessageBox.Yes | QMessageBox.Cancel, parent)
        box.button(QMessageBox.Yes).setText(tr("Delete"))
        box.button(QMessageBox.Cancel).setText(tr("Cancel"))
        box.setDefaultButton(QMessageBox.Cancel)
        if box.exec() != QMessageBox.Yes:
            return False
        return self._apply(lambda d: presets.delete(d, preset_id), parent)

    # --- внутреннее ---

    def _create(self, name: str, color: Optional[str], copy_from: Optional[str],
                parent: Optional[QWidget]) -> Optional[str]:
        created: list[str] = []
        if self._apply(lambda d: created.append(presets.create(d, name, color, copy_from)), parent):
            self.created.emit(created[0])
            return created[0]
        return None

    def _apply(self, mutate: Callable[[dict], None], parent: Optional[QWidget]) -> bool:
        try:
            self._update(mutate)
        except (ConfigError, OSError, KeyError, ValueError) as exc:
            log.error("Пресеты: не удалось сохранить: %s", exc)
            if parent is not None:
                QMessageBox.warning(parent, tr("Presets"), tr("Could not save: {error}", error=exc))
            return False
        return True
