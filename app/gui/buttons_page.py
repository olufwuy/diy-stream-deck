"""Раздел «Кнопки»: вкладки пресетов, превью устройства 2×4 и панель выбранной кнопки.

Шаг 2b — редактирование: подпись, иконка, действие (клавиши / медиа в приложении), цвет подсветки,
«Выполнить сейчас». Изменения сохраняются в config.json сами (текст — через полсекунды после
последнего символа или при уходе из поля). Невалидное (например, неизвестная клавиша) не сохраняется —
поле подсвечивается, кнопка продолжает работать по прежней настройке.

Этап 3: действие выбирается в отдельном окне (action_picker.py), комбинацию можно записать
с клавиатуры (key_recorder.py), приложение для медиа — выбрать из запущенных плееров.
Макет — docs/design/source/1 · Кнопки — редактор раскладки.pdf, разметка — Main.dc.html.
"""

import copy
import logging
import os
import re
from urllib.parse import urlsplit
from typing import Callable, Optional

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QMouseEvent, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLayout, QLineEdit, QMenu, QMessageBox,
                               QPlainTextEdit,
                               QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

import keys
import macros as macro_logic
import obs
import presets as preset_logic
from config import BUTTON_COUNT, HTTP_METHODS, MEDIA_COMMANDS, ConfigError
from gui import icons, theme
from gui.action_catalog import build_button, current_action_id, media_keys
from gui.action_picker import ActionPicker
from gui.describe import (ButtonView, audio_command_titles, describe, icon_titles, media_command_titles,
                          preset_color, preset_title)
from gui.device_grid import MAX_WIDTH, DeviceGrid
from gui.key_recorder import KeyRecorder
from gui.preset_ops import PresetOps
from gui.widgets import ComboBox, SpinBox, Swatch, keep_width
from i18n import tr

log = logging.getLogger("gui")

INSPECTOR_WIDTH = 360
TYPING_SAVE_MS = 500          # сохранить текст через столько после последнего символа



def record_text() -> str:
    return "  " + tr("Record")   # пробелы — отступ от красной точки


RECORD_AFTER_PICK = ("key_single", "key_combo")   # после выбора этих действий сразу включаем запись

VOLUME_COMMANDS = ("volume_up", "volume_down")


def app_notes() -> dict[str, str]:
    return {
        "media": tr("Part of the media session name: spotify, chrome, comet..."),
        "audio": tr("Part of the exe name: spotify, chrome, discord..."),
    }


def session_texts() -> dict[str, tuple[str, str, str]]:
    """Меню «Запущенные»: (пока ищем, ничего не нашли, подсказка кнопки)."""
    return {
        "media": (tr("Looking for players..."), tr("No players running - start some music"),
                  tr("Pick from the players currently open in Windows")),
        "audio": (tr("Looking for programs..."), tr("No programs with sound - play sound in the one you need"),
                  tr("Pick from the programs currently in the volume mixer")),
        "obs": (tr("Asking OBS..."), tr("Nothing found in OBS"), tr("Pick from the list of what is running in OBS")),
    }


def obs_fields() -> dict[str, tuple[str, str]]:
    """Поле с именем у действий OBS: (название, пояснение)."""
    return {
        "scene": (tr("Scene"), tr("The scene name exactly as in OBS - easier to pick from the list.")),
        "source_mute": (tr("Audio source"), tr("The source name exactly as in OBS - easier to pick from the list.")),
        "source_visible": (tr("Source"), tr("The source name exactly as in OBS, from the current scene - easier to pick from the list.")),
    }


def program_filter() -> str:
    return tr("Programs (*.exe *.lnk *.bat *.cmd);;All files (*)")


def all_files_filter() -> str:
    return tr("All files (*)")


def path_empty() -> str:
    return tr("Specify a program or file")


def target_empty() -> str:
    return tr("Specify a link, folder or file")


def url_invalid() -> str:
    return tr("The address must start with http:// or https://")


def _url_ok(url: str) -> bool:
    url = url.strip()
    try:
        host = urlsplit(url).hostname
    except ValueError:
        return False
    return url.lower().startswith(("http://", "https://")) and bool(host)


def env_note() -> str:
    return tr("You can use %USERPROFILE%, %APPDATA% and other Windows variables.")


def info_notes() -> dict[tuple[str, str], tuple[str, str]]:
    """Действия без настроек — только пояснение: (заголовок, текст)."""
    return {
        ("audio", "mic_mute"): (tr("Input device"), tr("The default Windows microphone. A notification tells the new "
                                                       "state (if notifications are enabled in Settings).")),
        ("obs", "stream"): (tr("OBS"), tr("Starts or stops the stream. The double-press confirmation is turned off in "
                                          "Settings, the OBS connection is set up in Integrations.")),
        ("obs", "record"): (tr("OBS"), tr("Starts or stops recording. The OBS connection is set up in Integrations.")),
    }


def _has_app(view: ButtonView) -> bool:
    """У действия есть поле «Приложение»."""
    if view.kind == "obs":
        return view.command in obs.TARGET_COMMANDS
    return view.kind == "media" or (view.kind == "audio" and view.command != "mic_mute")


def mode_notes() -> dict[str, str]:
    return {
        "event": tr("The device reports the press, the program on the PC performs the action."),
        "key": tr("The combination is written to the device: it works without the program, in games and in "
                  "administrator windows."),
    }

CHECK_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
             f'<path d="m3 8.5 3 3 7-7" fill="none" stroke="{theme.OK}" stroke-width="1.8"/></svg>')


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


def _set_text(edit: QLineEdit, text: str) -> None:
    """Не трогать поле, если текст тот же, — иначе прыгает курсор, пока человек печатает."""
    if edit.text() != text:
        edit.setText(text)


def _without_active(data: dict) -> dict:
    return {k: v for k, v in data.items() if k != "active_preset"}


def _set_invalid(widget: QWidget, invalid: bool) -> None:
    if widget.property("invalid") != invalid:
        widget.setProperty("invalid", invalid)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


def _menu(parent: QWidget) -> QMenu:
    menu = QMenu(parent)
    menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WA_TranslucentBackground)
    return menu


class Inspector(QWidget):
    """Правая панель выбранной кнопки. Сама данные не меняет — сообщает сигналами, что выбрал человек."""

    label_edited = Signal(str)
    icon_chosen = Signal(str)            # "" — подбирать по действию
    change_requested = Signal()          # «Изменить» / «Назначить» — открыть окно выбора действия
    keys_edited = Signal(str)            # только проверенная строка клавиш
    keys_recorded = Signal(str)          # записано с клавиатуры / выбрано из списка — сохранить сразу
    app_edited = Signal(str)             # только непустое имя приложения
    command_chosen = Signal(str)
    step_edited = Signal(int)            # шаг громкости, %
    mode_chosen = Signal(str)            # "key" — выполняет плата, "event" — программа
    color_chosen = Signal(object)        # "#RRGGBB" или None
    clear_requested = Signal()
    run_requested = Signal()
    typing_finished = Signal()           # ушли из текстового поля — сохранить сразу
    sessions_requested = Signal()        # нужен список запущенных плееров
    sessions_ready = Signal(object)      # list[SessionInfo] | None — приходит из потока медиа
    preset_target_chosen = Signal(str)   # «Переключить на пресет»: на какой
    text_edited = Signal(str)            # «Текстовый макрос»: непустой текст
    macro_chosen = Signal(str)           # «Макрос»: какой
    open_macro_requested = Signal(str)   # «Открыть в «Макросах»»
    path_edited = Signal(str)            # «Запустить программу»: непустой путь
    args_edited = Signal(str)            # «Запустить программу»: аргументы (можно пустые)
    url_edited = Signal(str)             # «HTTP-запрос»: адрес, начинается с http:// или https://
    method_chosen = Signal(str)          # «HTTP-запрос»: метод, "" — Auto (поле method убирается)
    body_edited = Signal(str)            # «HTTP-запрос»: тело (можно пустое)
    target_edited = Signal(str)          # «Открыть ссылку или папку»: непустой адрес

    def __init__(self):
        super().__init__()
        self.setObjectName("Inspector")
        self.setAttribute(Qt.WA_StyledBackground)
        self._view = ButtonView(1, assigned=False)
        self._editable = True
        self._run_allowed = True

        # --- шапка ---
        self._caption = _label(name="Caption")
        self._title = _label(name="InspectorTitle", wrap=True)
        self._clear_button = QPushButton()
        self._clear_button.setObjectName("IconButton")
        self._clear_button.setIcon(icons.icon("trash", 16))
        self._clear_button.setIconSize(QSize(16, 16))
        self._clear_button.setToolTip(tr("Clear button"))
        self._clear_button.setCursor(Qt.PointingHandCursor)
        self._clear_button.clicked.connect(self.clear_requested.emit)

        self._banner = _label(name="Banner", wrap=True)
        self._banner.hide()

        # --- подпись и иконка ---
        self._label_edit = QLineEdit()
        self._label_edit.setPlaceholderText(tr("Label on the tile"))
        self._label_edit.textEdited.connect(self.label_edited.emit)
        self._label_edit.editingFinished.connect(self.typing_finished.emit)

        self._icon_combo = ComboBox()
        self._icon_combo.setIconSize(QSize(18, 18))
        self._icon_combo.addItem(tr("Auto - by action"), "")
        for name, title in icon_titles().items():
            self._icon_combo.addItem(QIcon(icons.render_svg(icons.TILE_ICONS[name], 18, theme.TEXT)), title, name)
        self._icon_combo.activated.connect(lambda i: self.icon_chosen.emit(self._icon_combo.itemData(i)))

        # --- действие ---
        self._chip = _label(name="Chip")
        self._action = _label(name="ActionTitle", wrap=True)
        self._change = QPushButton(tr("Change"))
        self._change.setObjectName("LinkButton")
        self._change.setCursor(Qt.PointingHandCursor)
        self._change.clicked.connect(self.change_requested.emit)
        action_card = QFrame()
        action_card.setObjectName("ActionCard")
        card = QHBoxLayout(action_card)
        card.setContentsMargins(12, 8, 8, 8)
        card.setSpacing(10)
        card.addWidget(self._chip, 0, Qt.AlignVCenter)
        card.addWidget(self._action, 1)
        card.addWidget(self._change, 0, Qt.AlignVCenter)

        # параметры клавиш: плашки + «Записать», список медиаклавиш, ручной ввод
        self._keycaps = QHBoxLayout()
        self._keycaps.setSpacing(6)
        self._recorder = KeyRecorder(self)
        self._record = QPushButton(record_text())
        self._record.setObjectName("RecordButton")
        self._record.setIcon(QIcon(_dot(theme.ERROR, 7)))
        self._record.setIconSize(QSize(7, 7))
        self._record.setCursor(Qt.PointingHandCursor)
        self._record.setToolTip(tr("Click, then press the key or combination you need. Esc cancels."))
        self._record.clicked.connect(self._toggle_recording)
        self._recorder.active_changed.connect(self._on_recording_changed)
        self._recorder.preview.connect(lambda text: self._record.setText(text or tr("Press...")))
        self._recorder.recorded.connect(self._on_recorded)
        keycaps_row = QHBoxLayout()
        keycaps_row.setSpacing(8)
        keycaps_row.addLayout(self._keycaps, 1)
        keycaps_row.addWidget(self._record, 0, Qt.AlignVCenter)

        self._media_key_combo = ComboBox()
        for name, title in media_keys():
            self._media_key_combo.addItem(title, name)
        self._media_key_combo.activated.connect(
            lambda i: self.keys_recorded.emit(self._media_key_combo.itemData(i)))
        self._media_key_box = self._boxed(tr("Media key"), self._media_key_combo)
        self._keys_edit = QLineEdit()
        self._keys_edit.setObjectName("MonoEdit")
        self._keys_edit.setPlaceholderText("ctrl+shift+m")
        self._keys_edit.textEdited.connect(self._on_keys_edited)
        self._keys_edit.editingFinished.connect(self.typing_finished.emit)
        self._keys_error = _label(name="FieldError", wrap=True)
        self._keys_panel = QWidget()
        kp = QVBoxLayout(self._keys_panel)
        kp.setContentsMargins(0, 0, 0, 0)
        kp.setSpacing(8)
        kp.setSpacing(18)
        kp.addLayout(keycaps_row)
        kp.addWidget(self._media_key_box)
        kp.addLayout(self._field(tr("Keys"), self._keys_edit, self._keys_error, _label(
            tr("Or type manually: ctrl+shift+m, f13, volume_mute... Alt+Tab and Win+... only this way."),
            "Note", wrap=True)))

        # параметры медиа
        self._app_edit = QLineEdit()
        self._app_edit.setPlaceholderText("spotify")
        self._app_edit.textEdited.connect(self._on_app_edited)
        self._app_edit.editingFinished.connect(self.typing_finished.emit)
        self._app_error = _label(name="FieldError", wrap=True)
        self._sessions_button = QPushButton(tr("Running"))
        self._sessions_button.setObjectName("DialogButton")
        self._sessions_button.setCursor(Qt.PointingHandCursor)
        self._sessions_button.clicked.connect(self._ask_sessions)
        self.sessions_ready.connect(self._show_sessions)
        self._sessions_menu: Optional[QMenu] = None
        app_row = QHBoxLayout()
        app_row.setSpacing(8)
        app_row.addWidget(self._app_edit, 1)
        app_row.addWidget(self._sessions_button)
        # параметры «пресет»: на какой переключать (для «следующий/предыдущий» — только пояснение)
        self._preset_combo = ComboBox()
        self._preset_combo.activated.connect(
            lambda i: self.preset_target_chosen.emit(self._preset_combo.itemData(i)))
        self._preset_combo_box = self._boxed(tr("Preset"), self._preset_combo)
        self._preset_note = _label(name="Note", wrap=True)
        # параметры «текстовый макрос»
        self._text_edit = QPlainTextEdit()
        self._text_edit.setObjectName("TextMacroEdit")
        self._text_edit.setPlaceholderText(tr("The text the button will type"))
        self._text_edit.setFixedHeight(110)
        self._text_edit.setTabChangesFocus(True)
        self._text_edit.textChanged.connect(self._on_text_changed)
        self._text_error = _label(tr("Enter some text"), "FieldError")
        self._text_error.hide()
        text_note = _label(tr("Typed like from a keyboard, in any layout; Enter adds a new line."), "Note", wrap=True)
        text_note.setMinimumHeight(text_note.heightForWidth(INSPECTOR_WIDTH - 50))
        self._text_panel = self._boxed(tr("Text"), self._text_edit, self._text_error, text_note)
        self._text_typing = False      # меняем поле сами — не считать это правкой
        self._text_invalid = False     # человек стёр весь текст — такое не сохраняем

        # параметры «макрос»
        self._macro_combo = ComboBox()
        self._macro_combo.activated.connect(lambda i: self.macro_chosen.emit(self._macro_combo.itemData(i)))
        open_macro = QPushButton(tr("Open in Macros"))
        open_macro.setObjectName("LinkButton")
        open_macro.setCursor(Qt.PointingHandCursor)
        open_macro.clicked.connect(lambda: self.open_macro_requested.emit(self._view.macro))
        self._macro_steps = _label(name="Note", wrap=True)
        macro_row = QHBoxLayout()
        macro_row.addWidget(self._macro_steps, 1)
        macro_row.addWidget(open_macro, 0, Qt.AlignTop)
        self._macro_panel = self._boxed(tr("Macro"), self._macro_combo, macro_row)
        self._macro_summaries: dict[str, str] = {}

        self._preset_panel = QWidget()
        pp = QVBoxLayout(self._preset_panel)
        pp.setContentsMargins(0, 0, 0, 0)
        pp.setSpacing(8)
        pp.addWidget(self._preset_combo_box)
        pp.addWidget(self._preset_note)

        self._command_combo = ComboBox()      # пункты зависят от действия — см. _show_app_panel
        self._command_combo.activated.connect(lambda i: self.command_chosen.emit(self._command_combo.itemData(i)))
        self._media_panel = QWidget()
        mp = QVBoxLayout(self._media_panel)
        mp.setContentsMargins(0, 0, 0, 0)
        mp.setSpacing(18)
        self._app_note = _label(name="Note", wrap=True)
        app_field = self._field(tr("App"), app_row, self._app_error, self._app_note)
        self._app_title = app_field.itemAt(0).widget()
        mp.addLayout(app_field)
        self._command_box = self._boxed(tr("Command"), self._command_combo)
        mp.addWidget(self._command_box)
        self._step_spin = SpinBox()
        self._step_spin.setRange(1, 100)
        self._step_spin.setSuffix(" %")
        self._step_spin.valueChanged.connect(self.step_edited.emit)
        self._step_spin.editingFinished.connect(self.typing_finished.emit)
        step_row = QHBoxLayout()
        step_row.addWidget(self._step_spin)
        step_row.addStretch()
        self._step_box = self._boxed(tr("Step per press"), step_row)
        mp.addWidget(self._step_box)

        # параметры «запустить программу»
        self._path_edit = QLineEdit()
        self._path_edit.setPlaceholderText(r"C:\Program Files\OBS\obs64.exe")
        self._path_edit.textEdited.connect(self._on_path_edited)
        self._path_edit.editingFinished.connect(self.typing_finished.emit)
        self._path_error = _label(name="FieldError", wrap=True)
        self._path_browse = QPushButton(tr("Browse..."))
        self._path_browse.setObjectName("DialogButton")
        self._path_browse.setCursor(Qt.PointingHandCursor)
        self._path_browse.clicked.connect(self._browse_program)
        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        path_row.addWidget(self._path_edit, 1)
        path_row.addWidget(self._path_browse)
        self._args_edit = QLineEdit()
        self._args_edit.setPlaceholderText("--minimized")
        self._args_edit.textEdited.connect(self.args_edited.emit)
        self._args_edit.editingFinished.connect(self.typing_finished.emit)
        self._launch_panel = QWidget()
        lp = QVBoxLayout(self._launch_panel)
        lp.setContentsMargins(0, 0, 0, 0)
        lp.setSpacing(18)
        lp.addLayout(self._field(tr("Program or file"), path_row, self._path_error, _label(
            env_note(), "Note", wrap=True)))
        lp.addWidget(self._boxed(tr("Arguments (optional)"), self._args_edit))

        # параметры «открыть ссылку или папку»
        self._target_edit = QLineEdit()
        self._target_edit.setPlaceholderText(tr("https://... or C:\\folder"))
        self._target_edit.textEdited.connect(self._on_target_edited)
        self._target_edit.editingFinished.connect(self.typing_finished.emit)
        self._target_error = _label(name="FieldError", wrap=True)
        self._folder_browse = QPushButton(tr("Folder..."))
        self._file_browse = QPushButton(tr("File..."))
        for button, slot in ((self._folder_browse, self._browse_folder), (self._file_browse, self._browse_file)):
            button.setObjectName("DialogButton")
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(slot)
        browse_row = QHBoxLayout()
        browse_row.setSpacing(8)
        browse_row.addWidget(self._folder_browse)
        browse_row.addWidget(self._file_browse)
        browse_row.addStretch()
        self._open_panel = QWidget()
        op = QVBoxLayout(self._open_panel)
        op.setContentsMargins(0, 0, 0, 0)
        op.setSpacing(8)
        op.addLayout(self._field(tr("Link, folder or file"), self._target_edit, self._target_error, browse_row,
                                 _label(env_note(), "Note", wrap=True)))

        # параметры «HTTP-запрос»
        self._method_combo = ComboBox()
        for method in ("", *HTTP_METHODS):
            self._method_combo.addItem(method or tr("Auto"), method)
        self._method_combo.activated.connect(lambda i: self.method_chosen.emit(self._method_combo.itemData(i)))
        self._url_edit = QLineEdit()
        self._url_edit.setPlaceholderText("https://...")
        self._url_edit.textEdited.connect(self._on_url_edited)
        self._url_edit.editingFinished.connect(self.typing_finished.emit)
        self._url_error = _label(name="FieldError", wrap=True)
        self._body_edit = QPlainTextEdit()
        self._body_edit.setObjectName("TextMacroEdit")
        self._body_edit.setProperty("mono", True)
        self._body_edit.setFixedHeight(80)
        self._body_edit.setTabChangesFocus(True)
        self._body_edit.setPlaceholderText(tr("Request body (optional)"))
        self._body_edit.textChanged.connect(self._on_body_changed)
        self._http_syncing = False
        self._http_panel = QWidget()
        hp = QVBoxLayout(self._http_panel)
        hp.setContentsMargins(0, 0, 0, 0)
        hp.setSpacing(18)
        hp.addWidget(self._boxed(tr("Method"), self._method_combo,
                                 _label(tr("Auto: POST if there is a body, otherwise GET."), "Note", wrap=True)))
        hp.addLayout(self._field(tr("Address"), self._url_edit, self._url_error, _label(env_note(), "Note", wrap=True)))
        hp.addWidget(self._boxed(tr("Body"), self._body_edit, _label(
            tr("A body starting with { or [ is sent as JSON, otherwise as plain text."), "Note", wrap=True)))

        # действия без настроек — только пояснение (INFO_NOTES)
        self._info_note = _label(name="Note", wrap=True)
        self._info_panel = self._boxed("", self._info_note)
        self._info_title = self._info_panel.layout().itemAt(0).widget()

        # --- кто выполняет: «Устройство» (mode: key) — только для клавиши / комбинации / медиаклавиши ---
        segmented = QFrame()
        segmented.setObjectName("Segmented")
        seg = QHBoxLayout(segmented)
        seg.setContentsMargins(4, 4, 4, 4)
        seg.setSpacing(4)
        self._seg_key = QPushButton(tr("Device"))
        self._seg_event = QPushButton(tr("Program"))
        for button in (self._seg_key, self._seg_event):
            button.setObjectName("SegmentLive")   # живой переключатель, как «Пустой / Копия» в окне пресета
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            seg.addWidget(button)
        self._seg_key.clicked.connect(lambda: self.mode_chosen.emit("key"))
        self._seg_event.clicked.connect(lambda: self.mode_chosen.emit("event"))
        self._mode_note = _label(name="Note", wrap=True)
        self._mode_box = self._boxed(tr("Performed by"), segmented, self._mode_note)

        # --- подсветка ---
        swatches = QHBoxLayout()
        swatches.setSpacing(4)
        self._swatches = [Swatch(c) for c in theme.LIGHT_COLORS]
        for swatch in self._swatches:
            swatch.clicked.connect(self._on_swatch)
            swatches.addWidget(swatch)
        swatches.addStretch()
        self._light_note = _label(name="Note", wrap=True)
        self._light_box = self._boxed(tr("Backlight"), swatches, self._light_note)

        self._run = QPushButton(tr("Run now"))
        self._run.setObjectName("SecondaryButton")
        self._run.setCursor(Qt.PointingHandCursor)
        self._run.setToolTip(tr("Like a press on the device. Keys go to the active window - right now that is the "
                                "settings window."))
        self._run.clicked.connect(self.run_requested.emit)

        # --- раскладка панели ---
        head_text = QVBoxLayout()
        head_text.setSpacing(2)
        head_text.addWidget(self._caption)
        head_text.addWidget(self._title)
        head = QHBoxLayout()
        head.setSpacing(12)
        head.addLayout(head_text, 1)
        head.addWidget(self._clear_button, 0, Qt.AlignTop)

        self._label_box = self._boxed(tr("Label"), self._label_edit)
        self._icon_box = self._boxed(tr("Icon"), self._icon_combo)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(18)
        layout.addLayout(head)
        layout.addWidget(self._banner)
        layout.addWidget(self._label_box)
        layout.addWidget(self._icon_box)
        layout.addLayout(self._field(tr("Action"), action_card))
        layout.addWidget(self._keys_panel)
        layout.addWidget(self._media_panel)
        layout.addWidget(self._info_panel)
        layout.addWidget(self._launch_panel)
        layout.addWidget(self._open_panel)
        layout.addWidget(self._http_panel)
        layout.addWidget(self._preset_panel)
        layout.addWidget(self._text_panel)
        layout.addWidget(self._macro_panel)
        layout.addWidget(self._mode_box)
        layout.addWidget(self._light_box)
        layout.addStretch()
        layout.addWidget(self._run)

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

    def minimumSizeHint(self) -> QSize:
        # QScrollArea берёт высоту из minimumSizeHint, а он не учитывает перенос строк в подсказках —
        # без этого длинные подписи обрезаются и наезжают друг на друга.
        layout = self.layout()
        width = INSPECTOR_WIDTH - 2
        if layout is not None and layout.hasHeightForWidth():
            return QSize(width, layout.totalHeightForWidth(width))
        return super().minimumSizeHint()

    def _boxed(self, title: str, *items) -> QWidget:
        box = QWidget()
        layout = self._field(title, *items)
        layout.setContentsMargins(0, 0, 0, 0)
        box.setLayout(layout)
        return box

    # --- показать кнопку ---

    def show_button(self, view: ButtonView) -> None:
        changed_button = view.number != self._view.number
        if changed_button:
            self._recorder.cancel()
        self._view = view
        assigned = view.assigned

        self._caption.setText(tr("Button {n}", n=view.number))
        self._title.setText(view.title)
        self._clear_button.setVisible(assigned)

        _set_text(self._label_edit, view.label)
        self._icon_combo.setCurrentIndex(max(0, self._icon_combo.findData(view.icon_set)))
        self._label_box.setVisible(assigned)
        self._icon_box.setVisible(assigned)

        self._chip.setText(view.category or "—")
        self._chip.setVisible(assigned)
        self._action.setText(view.action if assigned else tr("Not assigned"))
        self._change.setText(tr("Change") if assigned else tr("Assign"))

        self._keys_panel.setVisible(view.kind == "key")
        if view.kind == "key":
            # пока поле с ошибкой, а кнопку не меняли — оставляем то, что человек напечатал
            if changed_button or not self._keys_edit.property("invalid"):
                _set_text(self._keys_edit, view.keys)
                self._show_keys_error(None)
            self._show_keycaps(view.keycaps)
            is_media_key = view.is_media_key
            self._media_key_box.setVisible(is_media_key)
            if is_media_key:
                index = self._media_key_combo.findData(view.keys.strip().lower())
                self._media_key_combo.setCurrentIndex(max(0, index))

        self._media_panel.setVisible(_has_app(view))
        if _has_app(view):
            self._show_app_panel(view, changed_button)
        info = info_notes().get((view.kind, view.command))
        self._info_panel.setVisible(info is not None)
        if info:
            self._info_title.setText(info[0])
            self._info_note.setText(info[1])
            self._info_note.setMinimumHeight(self._info_note.heightForWidth(INSPECTOR_WIDTH - 50))

        self._launch_panel.setVisible(view.kind == "launch")
        if view.kind == "launch":
            if changed_button or not self._path_edit.property("invalid"):
                if self._path_edit.text().strip() != view.path:    # пробел на краю не трогаем: прыгнет курсор
                    self._path_edit.setText(view.path)
                self._show_path_error(None if view.path.strip() else path_empty())
            _set_text(self._args_edit, view.args)
        self._open_panel.setVisible(view.kind == "open")
        if view.kind == "open" and (changed_button or not self._target_edit.property("invalid")):
            if self._target_edit.text().strip() != view.target:
                self._target_edit.setText(view.target)
            self._show_target_error(None if view.target.strip() else target_empty())

        self._http_panel.setVisible(view.kind == "http")
        if view.kind == "http":
            self._method_combo.setCurrentIndex(max(0, self._method_combo.findData(view.method)))
            if changed_button or not self._url_edit.property("invalid"):
                if self._url_edit.text().strip() != view.url:
                    self._url_edit.setText(view.url)
                self._show_url_error(None if _url_ok(view.url) else url_invalid())
            if self._body_edit.toPlainText() != view.body:
                self._http_syncing = True
                self._body_edit.setPlainText(view.body)
                self._http_syncing = False

        self._text_panel.setVisible(view.kind == "text")
        # пока в поле ошибка (стёрли всё) и кнопку не меняли — оставляем то, что человек напечатал
        if view.kind == "text" and (changed_button or not self._text_invalid):
            if self._text_edit.toPlainText() != view.text:
                self._text_typing = True
                self._text_edit.setPlainText(view.text)
                self._text_typing = False
            self._text_error.hide()
            self._text_invalid = False

        self._macro_panel.setVisible(view.kind == "macro")
        if view.kind == "macro":
            self._macro_combo.setCurrentIndex(max(0, self._macro_combo.findData(view.macro)))
            self._macro_steps.setText(self._macro_summaries.get(view.macro, ""))
            self._macro_steps.setMinimumHeight(self._macro_steps.heightForWidth(INSPECTOR_WIDTH - 200))

        self._preset_panel.setVisible(view.kind == "preset")
        if view.kind == "preset":
            is_step = view.preset_target in ("next", "prev")
            self._preset_combo_box.setVisible(not is_step)
            if not is_step:
                self._preset_combo.setCurrentIndex(max(0, self._preset_combo.findData(view.preset_target)))
            self._preset_note.setText(tr("In a loop, in the order of the cards in Presets.") if is_step
                                      else tr("Pressing it switches the device to this preset."))
            # перенос строк во вложенном контейнере Qt не учитывает — задаём высоту сами
            self._preset_note.setMinimumHeight(self._preset_note.heightForWidth(INSPECTOR_WIDTH - 50))

        self._seg_key.setChecked(view.mode == "key")
        self._seg_event.setChecked(view.mode != "key")
        self._seg_key.setEnabled(self._editable and view.device_ok)
        self._mode_note.setText(mode_notes()[view.mode])
        self._mode_box.setVisible(assigned and view.device_ok)   # плата умеет только клавиши — для прочего выбора нет

        for swatch in self._swatches:
            swatch.checked = swatch.color == view.color
            swatch.update()
        self._light_note.setText(
            tr("The color of the stripe on the tile. Click again to remove it.") if view.color
            else tr("Not set - pick a color for the stripe on the tile."))
        self._light_box.setVisible(assigned)

        self._run.setEnabled(assigned and self._run_allowed)

    def _show_app_panel(self, view: ButtonView, changed_button: bool) -> None:
        """Поля «Медиа», «Звук» и OBS: приложение (сцена, источник), команда, шаг громкости."""
        if changed_button or not self._app_edit.property("invalid"):
            _set_text(self._app_edit, view.app)
            self._show_app_error(None)
        title, note = obs_fields()[view.command] if view.kind == "obs" else (tr("App"), app_notes()[view.kind])
        self._app_title.setText(title)
        self._app_note.setText(note)
        self._app_note.setMinimumHeight(self._app_note.heightForWidth(INSPECTOR_WIDTH - 50))
        self._app_edit.setPlaceholderText(title if view.kind == "obs" else "spotify")
        self._sessions_button.setText(tr("From OBS") if view.kind == "obs" else tr("Running"))
        self._sessions_button.setToolTip(session_texts()[view.kind][2])
        is_volume = view.kind == "audio" and view.command in VOLUME_COMMANDS
        if view.kind == "obs":
            self._command_box.hide()
            self._step_box.hide()
            return
        if view.kind == "media":
            commands, titles, caption = MEDIA_COMMANDS, media_command_titles(), True
        else:
            commands, titles, caption = VOLUME_COMMANDS, audio_command_titles(), is_volume
        if self._command_combo.findData(commands[0]) < 0:
            self._command_combo.clear()
            for command in commands:
                self._command_combo.addItem(titles.get(command, command), command)
        self._command_combo.setCurrentIndex(max(0, self._command_combo.findData(view.command)))
        self._command_box.setVisible(caption)
        self._step_box.setVisible(is_volume)
        if is_volume and self._step_spin.value() != view.step:
            self._step_spin.blockSignals(True)
            self._step_spin.setValue(view.step)
            self._step_spin.blockSignals(False)

    def set_presets(self, items: list[tuple[str, str]]) -> None:
        """Список пресетов (id, имя) для «Переключить на пресет»."""
        current = self._preset_combo.currentData()
        self._preset_combo.clear()
        for preset_id, name in items:
            self._preset_combo.addItem(name, preset_id)
        self._preset_combo.setCurrentIndex(max(0, self._preset_combo.findData(current)))

    def set_macros(self, items: list[tuple[str, str, str]]) -> None:
        """Макросы (id, имя, краткое содержание шагов) для действия «Макрос»."""
        self._macro_combo.clear()
        for macro_id, name, _ in items:
            self._macro_combo.addItem(name, macro_id)
        self._macro_summaries = {macro_id: summary for macro_id, _, summary in items}

    def set_run_allowed(self, allowed: bool, tooltip: str) -> None:
        """«Выполнить сейчас» — только для пресета, который включён: выполняется то, что на устройстве."""
        self._run_allowed = allowed
        self._run.setToolTip(tooltip)
        self._run.setEnabled(allowed and self._view.assigned)

    def set_editable(self, editable: bool, reason: str = "") -> None:
        """Выключить правку (например, когда в config.json ошибка и сохранять поверх нельзя)."""
        self._editable = editable
        self._banner.setText(reason)
        self._banner.setVisible(not editable and bool(reason))
        if not editable:
            self._recorder.cancel()
        for widget in (self._label_edit, self._icon_combo, self._change, self._keys_edit, self._app_edit,
                       self._command_combo, self._step_spin, self._clear_button, self._record, self._media_key_combo,
                       self._preset_combo, self._text_edit, self._macro_combo, self._path_edit, self._args_edit,
                       self._path_browse, self._target_edit, self._method_combo, self._url_edit, self._body_edit, self._folder_browse, self._file_browse,
                       self._sessions_button, self._seg_event, *self._swatches):
            widget.setEnabled(editable)
        self._seg_key.setEnabled(editable and self._view.device_ok)

    def focus_main_field(self) -> None:
        """После смены типа действия — сразу в поле, текст выделен, чтобы печатать поверх."""
        edit = self._keys_edit if self._view.kind == "key" else self._app_edit if _has_app(self._view) else None
        edit = {"launch": self._path_edit, "open": self._target_edit, "http": self._url_edit}.get(self._view.kind, edit)
        if self._view.kind == "text":
            edit = self._text_edit
        if edit:
            edit.setFocus()
            edit.selectAll()

    def _on_text_changed(self) -> None:
        if self._text_typing:
            return
        text = self._text_edit.toPlainText()
        self._text_invalid = not text.strip()
        self._text_error.setVisible(self._text_invalid)
        if text.strip():
            self.text_edited.emit(text)

    # --- внутреннее ---

    def _show_keycaps(self, caps: list[str]) -> None:
        _clear(self._keycaps)
        for cap in caps:
            self._keycaps.addWidget(_label(cap, "Keycap"))
        self._keycaps.addStretch()

    def _show_keys_error(self, error: Optional[str]) -> None:
        _set_invalid(self._keys_edit, error is not None)
        self._keys_error.setText(error or "")
        self._keys_error.setVisible(error is not None)

    def _show_app_error(self, error: Optional[str]) -> None:
        _set_invalid(self._app_edit, error is not None)
        self._app_error.setText(error or "")
        self._app_error.setVisible(error is not None)

    def _on_keys_edited(self, text: str) -> None:
        try:
            keys.parse_keys(text)
        except ValueError as exc:
            self._show_keys_error(str(exc).capitalize())
            return
        self._show_keys_error(None)
        self.keys_edited.emit(text)   # как напечатано: иначе при наборе пробела курсор прыгнет

    def _on_app_edited(self, text: str) -> None:
        if not text.strip():
            self._show_app_error(tr("Specify a name") if self._view.kind == "obs" else tr("Specify an app"))
            return
        self._show_app_error(None)
        self.app_edited.emit(text)

    def _show_path_error(self, error: Optional[str]) -> None:
        _set_invalid(self._path_edit, error is not None)
        self._path_error.setText(error or "")
        self._path_error.setVisible(error is not None)

    def _show_target_error(self, error: Optional[str]) -> None:
        _set_invalid(self._target_edit, error is not None)
        self._target_error.setText(error or "")
        self._target_error.setVisible(error is not None)

    def _on_path_edited(self, text: str) -> None:
        if not text.strip():
            self._show_path_error(path_empty())
            return
        self._show_path_error(None)
        self.path_edited.emit(text.strip())

    def _show_url_error(self, error: Optional[str]) -> None:
        _set_invalid(self._url_edit, error is not None)
        self._url_error.setText(error or "")
        self._url_error.setVisible(error is not None)

    def _on_url_edited(self, text: str) -> None:
        if not _url_ok(text):
            self._show_url_error(url_invalid())
            return
        self._show_url_error(None)
        self.url_edited.emit(text.strip())

    def _on_body_changed(self) -> None:
        if not self._http_syncing:
            self.body_edited.emit(self._body_edit.toPlainText())

    def _on_target_edited(self, text: str) -> None:
        if not text.strip():
            self._show_target_error(target_empty())
            return
        self._show_target_error(None)
        self.target_edited.emit(text.strip())

    def _browse_program(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("Program or file"), self._path_edit.text(), program_filter())
        if path:
            path = os.path.normpath(path)
            _set_text(self._path_edit, path)
            self._on_path_edited(path)
            self.typing_finished.emit()

    def _browse_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, tr("Folder"), self._target_edit.text())
        self._pick_target(path)

    def _browse_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("File"), self._target_edit.text(), all_files_filter())
        self._pick_target(path)

    def _pick_target(self, path: str) -> None:
        if path:
            path = os.path.normpath(path)
            _set_text(self._target_edit, path)
            self._on_target_edited(path)
            self.typing_finished.emit()

    def _on_swatch(self, color: str) -> None:
        self.color_chosen.emit(None if color == self._view.color else color)

    # запись с клавиатуры

    def start_recording(self) -> None:
        if self._view.kind == "key" and self._editable:
            self._recorder.start()

    def _toggle_recording(self) -> None:
        if self._recorder.active:
            self._recorder.cancel()
        else:
            self.start_recording()

    def _on_recording_changed(self, active: bool) -> None:
        self._record.setProperty("recording", active)
        self._record.style().unpolish(self._record)
        self._record.style().polish(self._record)
        self._record.setText(tr("Press...") if active else record_text())

    def _on_recorded(self, text: str) -> None:
        _set_text(self._keys_edit, text)
        self._show_keys_error(None)
        self.keys_recorded.emit(text)

    # запущенные плееры

    def _ask_sessions(self) -> None:
        menu = _menu(self)
        menu.addAction(session_texts()[self._view.kind][0]).setEnabled(False)
        self._sessions_menu = menu
        self._sessions_kind = self._view.kind
        menu.popup(self._sessions_button.mapToGlobal(self._sessions_button.rect().bottomLeft()))
        self.sessions_requested.emit()

    def _show_sessions(self, sessions) -> None:
        menu = self._sessions_menu
        if menu is None or not menu.isVisible():
            return
        menu.clear()
        if sessions is None:
            menu.addAction(tr("Could not get the list - see the log")).setEnabled(False)
        elif not sessions:
            menu.addAction(session_texts()[self._sessions_kind][1]).setEnabled(False)
        # Только название приложения; несколько сессий одного приложения (вкладки браузера) — одной строкой.
        seen: set[str] = set()
        for session in sessions or []:
            app_id = session if isinstance(session, str) else session.app   # звук — имена, медиа — сессии
            title = app_id if self._sessions_kind == "obs" else media_app_title(app_id)
            if title.lower() in seen:
                continue
            seen.add(title.lower())
            menu.addAction(title, lambda app=app_id: self._pick_session(app))
        menu.adjustSize()

    def _pick_session(self, app_id: str) -> None:
        name = app_id if self._view.kind == "obs" else media_app_name(app_id)   # в OBS имя важно в точности
        _set_text(self._app_edit, name)
        self._on_app_edited(name)
        self.typing_finished.emit()


def media_app_title(app_id: str) -> str:
    """Название приложения для списка: "Spotify.exe" → "Spotify", "...!Microsoft.ZuneMusic" → "Microsoft.ZuneMusic",
    "Comet.TEOUT2ABPL3OYK4LULGU5N4QEU" → "Comet" (хвост-хэш, который меняется между установками, отрезаем)."""
    name = app_id.split("!")[-1]
    if name.lower().endswith(".exe"):
        name = name[:-4]
    head, _, tail = name.rpartition(".")
    if head and re.fullmatch(r"[A-Z0-9]{12,}", tail):
        name = head
    return name


def media_app_name(app_id: str) -> str:
    """Что вписать в "app" — то же название строчными. Сравнение в media.py — по вхождению
    без учёта регистра, так что часть имени подходит."""
    return media_app_title(app_id).lower()


class ButtonsPage(QWidget):
    open_macro_requested = Signal(str)   # показать макрос в разделе «Макросы»

    def __init__(self, save_config: Callable[[dict], None], run_button: Callable[[int], None],
                 request_media_sessions: Optional[Callable[[Callable], None]] = None,
                 preset_ops: Optional[PresetOps] = None,
                 request_audio_apps: Optional[Callable[[Callable], None]] = None,
                 request_obs_names: Optional[Callable[[str, Callable], None]] = None):
        """save_config — сохранить конфиг (бросает ConfigError / OSError); run_button(n) — выполнить кнопку;
        request_media_sessions(callback) — MediaController.request_sessions; preset_ops — действия с пресетами;
        request_audio_apps(callback) — AudioController.request_apps;
        request_obs_names(command, callback) — ObsController.request_names."""
        super().__init__()
        self._save_config = save_config
        self._run_button = run_button
        self._request_media_sessions = request_media_sessions
        self._request_audio_apps = request_audio_apps
        self._request_obs_names = request_obs_names
        self._ops = preset_ops
        self._data: dict = {}                      # конфиг с нашими правками (могут ждать сохранения)
        self._base: dict = {}                      # конфиг, как он последним пришёл из файла
        self._active: Optional[str] = None        # пресет, который сейчас редактируем (вкладка)
        self._device_active: Optional[str] = None  # пресет, включённый на устройстве
        self._connected = False
        self._error: Optional[str] = None
        self._views: list[ButtonView] = [ButtonView(n, assigned=False) for n in range(1, BUTTON_COUNT + 1)]
        self._selected = 1
        self._pending = False          # есть изменения, ждущие паузы в наборе
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self.flush)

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
        self._status_icon = QLabel()
        self._status_text = _label(name="HeaderStatus")
        head = QHBoxLayout(header)
        head.setContentsMargins(28, 18, 28, 18)
        head.setSpacing(16)
        head.addWidget(_label(tr("Buttons"), "PageTitle"))
        head.addWidget(self._tabs_box)
        head.addStretch()
        status = QHBoxLayout()
        status.setSpacing(8)
        status.addWidget(self._status_icon)
        status.addWidget(self._status_text)
        head.addLayout(status)

        # --- раскладка ---
        caption = QWidget()
        cap = QHBoxLayout(caption)
        cap.setContentsMargins(0, 0, 0, 0)
        self._preset_caption = _label(name="SectionCaption", wrap=True)   # в узком окне — в две строки
        self._device_caption = _label(name="SectionCaption")
        self._activate_link = QPushButton(tr("Enable this preset"))
        self._activate_link.setObjectName("SmallButton")
        self._activate_link.setCursor(Qt.PointingHandCursor)
        self._activate_link.setToolTip(tr("Make the preset active on the device"))
        self._activate_link.clicked.connect(self._activate_viewed)
        cap.addWidget(self._preset_caption, 1)
        cap.addWidget(self._device_caption, 0, Qt.AlignTop)
        self._caption_box = caption
        self._preset_caption.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self._device_caption.ensurePolished()
        self._activate_link.ensurePolished()
        # строка подписи = высота кнопки: правый текст центруется в ней, у левого сверху отступ до центра первой строки
        row_h = self._activate_link.sizeHint().height()
        self._device_caption.setMinimumHeight(row_h)
        self._device_caption.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        self._caption_top = max(0, (row_h - self._preset_caption.fontMetrics().height()) // 2)
        self._preset_caption.setContentsMargins(0, self._caption_top, 0, 0)
        widest = 0
        for text in (tr("Active ·"), tr("Active · no connection ·"), tr("Not active ·")):
            self._device_caption.setText(text)
            widest = max(widest, self._device_caption.sizeHint().width())
        self._side_width = widest + self._activate_link.sizeHint().width() + 2 * cap.spacing()   # справа от подписи слева
        caption.installEventFilter(self)   # резерв высоты подписи слева при смене размера
        cap.addWidget(self._activate_link, 0, Qt.AlignTop)

        self.grid = DeviceGrid()
        self.grid.selected.connect(self._select)
        self.grid.swapped.connect(self._swap)
        hint = _label(tr("Click a tile to configure it · drag to swap buttons · presses on the device light up the tile"), "Hint",
                      wrap=True)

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

        # --- правая панель ---
        self.inspector = Inspector()
        ins = self.inspector
        ins.label_edited.connect(lambda text: self._edit(lambda b: b.__setitem__("label", text), typing=True))
        ins.icon_chosen.connect(lambda name: self._edit(lambda b: self._set_optional(b, "icon", name)))
        ins.color_chosen.connect(lambda color: self._edit(lambda b: self._set_optional(b, "color", color)))
        ins.mode_chosen.connect(self._on_mode_chosen)
        ins.keys_edited.connect(lambda text: self._edit(lambda b: b.__setitem__("keys", text), typing=True))
        ins.app_edited.connect(lambda text: self._edit(
            lambda b: b.__setitem__("target" if b.get("action") == "obs" else "app", text), typing=True))
        ins.command_chosen.connect(lambda cmd: self._edit(lambda b: b.__setitem__("command", cmd)))
        ins.step_edited.connect(lambda step: self._edit(lambda b: b.__setitem__("step", step), typing=True))
        ins.keys_recorded.connect(lambda text: self._edit(lambda b: b.__setitem__("keys", text)))
        ins.preset_target_chosen.connect(lambda pid: self._edit(lambda b: b.__setitem__("preset", pid)))
        ins.text_edited.connect(lambda text: self._edit(lambda b: b.__setitem__("text", text), typing=True))
        ins.macro_chosen.connect(lambda mid: self._edit(lambda b: b.__setitem__("macro", mid)))
        ins.path_edited.connect(lambda text: self._edit(lambda b: b.__setitem__("path", text), typing=True))
        ins.args_edited.connect(lambda text: self._edit(lambda b: self._set_optional(b, "args", text if text.strip() else ""),
                                                         typing=True))
        ins.target_edited.connect(lambda text: self._edit(lambda b: b.__setitem__("target", text), typing=True))
        ins.url_edited.connect(lambda text: self._edit(lambda b: b.__setitem__("url", text), typing=True))
        ins.method_chosen.connect(lambda m: self._edit(lambda b: self._set_optional(b, "method", m)))
        ins.body_edited.connect(lambda text: self._edit(
            lambda b: self._set_optional(b, "body", text if text.strip() else ""), typing=True))
        ins.open_macro_requested.connect(self.open_macro_requested.emit)
        ins.change_requested.connect(self._open_picker)
        ins.sessions_requested.connect(self._ask_sessions)
        ins.clear_requested.connect(self._confirm_clear)
        ins.run_requested.connect(lambda: self._run_button(self._selected))
        ins.typing_finished.connect(self.flush)

        # В невысоком окне панель не влезает целиком — прокручиваем, а не сплющиваем.
        inspector_scroll = QScrollArea()
        inspector_scroll.setObjectName("InspectorScroll")
        inspector_scroll.setWidget(self.inspector)
        inspector_scroll.setWidgetResizable(True)
        inspector_scroll.setFrameShape(QFrame.NoFrame)
        inspector_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        keep_width(inspector_scroll)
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
        """data — ConfigStore.raw() (последний удачный конфиг), error — ConfigStore.error.
        Вызывается и после нашего же сохранения, и когда config.json поменяли руками."""
        base, self._base = self._base, data       # что последним приходило из файла (без наших правок)
        if self._pending and data != self._data:
            if _without_active(data) == _without_active(base):
                # пока печатали, переключили пресет (трей, устройство) — правку не теряем,
                # она сохранится поверх (включённый пресет при сохранении берётся из файла)
                data = {**self._data, "active_preset": data.get("active_preset")}
            else:
                # файл поменяли снаружи, пока мы ждали паузы в наборе: побеждает файл
                self._pending = False
                self._save_timer.stop()
        self._data = data
        self._error = error
        self._reserve_caption_height()
        presets = data.get("presets") if isinstance(data.get("presets"), dict) else {}
        previous_device = self._device_active
        self._device_active = preset_logic.active(data)
        # Смотрели включённый пресет и его переключили (трей, устройство) — переходим за ним;
        # смотрели другой — остаёмся на нём. Пресет удалили — показываем включённый.
        if self._active not in presets or self._active == previous_device:
            self._active = self._device_active

        self.inspector.set_presets([(pid, preset_title(data, pid)) for pid in presets])
        self.inspector.set_macros([(mid, macro_logic.title(data, mid),
                                    " → ".join(macro_logic.describe_step(s) for s in macro_logic.steps(data, mid)[:3])
                                    + (" → …" if len(macro_logic.steps(data, mid)) > 3 else ""))
                                   for mid in macro_logic.ids(data)])
        self._refresh_views()
        self._rebuild_tabs(presets)
        self._update_device_state()

        editable = bool(self._active) and not error
        reason = (tr("config.json has an error - fix the file and editing will work here again. "
                    "The buttons keep working with the previous version.") if error else "")
        self.inspector.set_editable(editable, reason)
        if error:
            self._set_status("warn", tr("config.json has an error - the previous settings are in use") if presets
                             else tr("config.json has an error"), error)
        elif self._status_text.text() == "" or self._status_kind == "warn":
            self._set_status("ok", tr("Running from config.json"))

    def set_connected(self, connected: bool) -> None:
        self._connected = connected
        if not connected:
            self.grid.clear_pressed()
        self._update_device_state()

    def on_button_event(self, number: int, pressed: bool) -> None:
        # Нажатия относятся к включённому пресету — подсвечиваем, только когда смотрим его.
        if self._active == self._device_active or not pressed:
            self.grid.set_pressed(number, pressed)

    def view_preset(self, preset_id: str) -> None:
        """Показать кнопки пресета (вкладка, «Изменить» в разделе «Пресеты»). Устройство не переключается."""
        if preset_id not in preset_logic.ids(self._data) or preset_id == self._active:
            return
        self.flush()
        self._active = preset_id
        self.grid.clear_pressed()
        self._refresh_views()
        self._rebuild_tabs(self._data.get("presets", {}))
        self._update_device_state()

    def eventFilter(self, obj, event) -> bool:
        if obj is self._caption_box and event.type() == QEvent.Resize:
            self._reserve_caption_height()
        return super().eventFilter(obj, event)

    def _reserve_caption_height(self) -> None:
        """Подпись слева занимает высоту самого длинного названия при самой узкой ширине, чтобы превью не прыгало."""
        lbl = self._preset_caption
        template = tr("Preset \"{name}\"", name="\0")
        presets = self._data.get("presets") if isinstance(self._data.get("presets"), dict) else {}
        width = max(1, self._caption_box.width() - self._side_width)
        h = max([lbl.fontMetrics().boundingRect(0, 0, width, 10000, Qt.TextWordWrap,
                                                template.replace("\0", preset_title(self._data, p))).height()
                 for p in presets] or [0])
        h += self._caption_top
        if h != lbl.minimumHeight():
            lbl.setMinimumHeight(h)

    def flush(self) -> None:
        """Сохранить отложенные изменения сейчас (уход из поля, выход из программы)."""
        self._save_timer.stop()
        if self._pending:
            self._save()

    # --- правка ---

    @staticmethod
    def _set_optional(button: dict, key: str, value) -> None:
        if value:
            button[key] = value
        else:
            button.pop(key, None)

    def _on_mode_chosen(self, mode: str) -> None:
        if mode == self.inspector._view.mode:   # тот же сегмент — не пишем конфиг, галочку возвращаем
            self.inspector.show_button(self.inspector._view)
            return
        self._edit(lambda b: self._set_optional(b, "mode", "key" if mode == "key" else ""))

    def _edit_preset(self, mutate: Callable[[dict], None], typing: bool = False) -> None:
        """Изменить активный пресет в копии конфига, показать и сохранить (текст — с паузой).
        Копия, а не правка на месте: self._data должен совпадать с тем, что лежит в ConfigStore."""
        if not self._active or self._error:
            return
        data = copy.deepcopy(self._data)
        preset = data["presets"][self._active]
        mutate(preset)
        self._data = data
        self._refresh_views()
        if typing:
            self._pending = True
            self._save_timer.start(TYPING_SAVE_MS)
        else:
            self._save_timer.stop()
            self._save()

    def _edit(self, mutate: Callable[[dict], None], typing: bool = False) -> None:
        """Изменить поля выбранной кнопки (только назначенной)."""
        key = str(self._selected)
        if self._views[self._selected - 1].assigned:
            self._edit_preset(lambda preset: mutate(preset[key]), typing)

    def _open_picker(self) -> None:
        if not self._active or self._error:
            return
        view = self._views[self._selected - 1]
        subtitle = tr("Button {n} · preset \"{name}\"", n=view.number, name=preset_title(self._data, self._active))
        picker = ActionPicker(self, subtitle, current_action_id(view))
        if picker.exec() and picker.chosen:
            self._apply_action(picker.chosen)

    def _apply_action(self, action_id: str) -> None:
        """Назначить выбранное в окне действие. Подпись, иконка и цвет кнопки сохраняются."""
        key = str(self._selected)
        if action_id == "macro" and not macro_logic.ids(self._data):
            self._assign_new_macro()
            return
        self._edit_preset(lambda preset: preset.__setitem__(
            key, build_button(action_id, preset.get(key, {}), self._data, self._active)))
        if action_id in RECORD_AFTER_PICK:
            self.inspector.start_recording()
        else:
            self.inspector.focus_main_field()

    def _assign_new_macro(self) -> None:
        """Макросов ещё нет — создать «Макрос 1» и сразу назначить кнопке (настроить — в «Макросах»)."""
        if not self._active or self._error:
            return
        key = str(self._selected)
        data = copy.deepcopy(self._data)
        macro_logic.create(data)
        preset = data["presets"][self._active]
        preset[key] = build_button("macro", preset.get(key, {}), data, self._active)
        self._data = data
        self._refresh_views()
        self._save_timer.stop()
        self._save()

    def _clear_selected(self) -> None:
        key = str(self._selected)
        self._edit_preset(lambda preset: preset.pop(key, None))

    def _ask_sessions(self) -> None:
        view = self._views[self._selected - 1]
        request = self._request_audio_apps if view.kind == "audio" else self._request_media_sessions
        if view.kind == "obs":
            ask = self._request_obs_names
            request = None if ask is None else lambda callback: ask(view.command, callback)
        if request is None:
            self.inspector.sessions_ready.emit(None)
            return
        # колбэк придёт из потока медиа / звука / OBS — сигнал сам доставит результат в главный поток
        request(self.inspector.sessions_ready.emit)

    def _confirm_clear(self) -> None:
        view = self._views[self._selected - 1]
        box = QMessageBox(QMessageBox.Question, tr("Clear button"),
                          tr("Remove the action, label and color of button {n} \"{title}\"?",
                             n=view.number, title=view.title),
                          QMessageBox.Yes | QMessageBox.Cancel, self)
        box.button(QMessageBox.Yes).setText(tr("Clear"))
        box.button(QMessageBox.Cancel).setText(tr("Cancel"))
        box.setDefaultButton(QMessageBox.Cancel)
        if box.exec() == QMessageBox.Yes:
            self._clear_selected()

    def _save(self) -> None:
        self._pending = False
        try:
            self._save_config(self._data)
        except ConfigError as exc:   # не должно случаться: поля проверяются до сохранения
            log.error("Не сохранил config.json: %s", exc)
            self._set_status("error", tr("Not saved: invalid setting"), str(exc))
        except OSError as exc:
            log.error("Не удалось записать config.json: %s", exc)
            self._set_status("error", tr("Could not write config.json"), str(exc))
        else:
            self._set_status("ok", tr("Saved to config.json"))

    # --- показ ---

    _status_kind = ""

    def _set_status(self, kind: str, text: str, tooltip: str = "") -> None:
        self._status_kind = kind
        if kind == "ok":
            self._status_icon.setPixmap(icons.render_svg(CHECK_SVG, 16))
        else:
            self._status_icon.setPixmap(_dot(theme.WARN if kind == "warn" else theme.ERROR, 8))
        self._status_text.setText(text)
        self._status_text.setToolTip(tooltip)

    def _refresh_views(self) -> None:
        presets = self._data.get("presets") if isinstance(self._data.get("presets"), dict) else {}
        buttons = presets.get(self._active, {}) if self._active else {}
        self._views = [describe(n, buttons.get(str(n)), self._data) for n in range(1, BUTTON_COUNT + 1)]
        self.grid.set_views(self._views)
        self.grid.swap_enabled = bool(self._active) and not self._error
        self.inspector.show_button(self._views[self._selected - 1])
        if self._active:
            self._preset_caption.setText(tr("Preset \"{name}\"", name=preset_title(self._data, self._active)))
        else:
            self._preset_caption.setText(tr("Config not loaded"))

    def _rebuild_tabs(self, presets: dict) -> None:
        _clear(self._tabs)
        for preset_id in presets:
            full = preset_title(self._data, preset_id, True)
            tab = QPushButton(preset_title(self._data, preset_id))
            tab.setObjectName("Tab")
            tab.setCursor(Qt.PointingHandCursor)
            tab.setProperty("active", preset_id == self._active)
            if preset_id == self._device_active:   # точка цвета пресета — включён на устройстве
                tab.setIcon(_dot(preset_color(self._data, preset_id) or theme.ACCENT))
                tab.setIconSize(QSize(6, 6))
            tip = tr("Show the preset buttons (the device does not switch)")
            tab.setToolTip(full + "\n" + tip if full != tab.text() else tip)
            tab.clicked.connect(lambda _=False, pid=preset_id: self.view_preset(pid))
            self._tabs.addWidget(tab)
        if self._ops is not None:
            plus = QPushButton()
            plus.setObjectName("TabPlus")
            plus.setIcon(icons.icon_from_svg(icons.LINE.format('<path d="M12 5v14M5 12h14"/>'), 14))
            plus.setIconSize(QSize(14, 14))
            plus.setCursor(Qt.PointingHandCursor)
            plus.setToolTip(tr("New preset"))
            plus.setEnabled(not self._error)
            plus.clicked.connect(self._create_preset)
            self._tabs.addWidget(plus)
        self._tabs_box.setVisible(bool(presets))

    def _update_device_state(self) -> None:
        """Подпись справа над превью и доступность «Выполнить сейчас» / «Включить»."""
        on_device = self._active is not None and self._active == self._device_active
        if on_device:
            self._device_caption.setText(tr("Active ·") if self._connected else tr("Active · no connection ·"))
        else:
            self._device_caption.setText(tr("Not active ·"))
        self._activate_link.setEnabled(not on_device and self._active is not None and not self._error)
        self._activate_link.setToolTip(tr("This preset is already active on the device") if on_device
                                       else tr("Make the preset active on the device"))
        self.inspector.set_run_allowed(
            on_device,
            tr("Like a press on the device. Keys go to the active window - right now that is the "
               "settings window.") if on_device
            else tr("The preset is not active - enable it to test the button"))

    def _activate_viewed(self) -> None:
        if self._ops is not None and self._active:
            self.flush()
            self._ops.activate(self._active, self)

    def _create_preset(self) -> None:
        if self._ops is not None:
            self.flush()
            new_id = self._ops.create(self)
            if new_id:
                self.view_preset(new_id)

    def _swap(self, a: int, b: int) -> None:
        """Поменять кнопки a и b местами в просматриваемом пресете (нет ключа = пустая кнопка)."""
        if not self._active or self._error:
            return
        self.flush()

        def mutate(preset: dict) -> None:
            ka, kb = str(a), str(b)
            va, vb = preset.pop(ka, None), preset.pop(kb, None)
            if va is not None:
                preset[kb] = va
            if vb is not None:
                preset[ka] = vb

        self._edit_preset(mutate)
        self.grid.set_selected(b)
        self._select(b)

    def _select(self, number: int) -> None:
        self.flush()
        self._selected = number
        self.inspector.show_button(self._views[number - 1])
