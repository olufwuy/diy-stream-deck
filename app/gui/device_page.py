"""Раздел «Устройство»: подключение, тест кнопок с журналом; подсветка, память и прошивка — позже.

Макет — docs/design/source/5 · Устройство.pdf, разметка — Device.dc.html.

«Тест кнопок»: пока раздел открыт и окно на экране, нажатия только пишутся в журнал, действия не
выполняются (можно выключить галочкой). Свернул окно или ушёл в трей — кнопки снова работают.
"""

import time
from collections import deque
from datetime import datetime
from typing import Callable, Optional

from PySide6.QtCore import QEvent, QObject, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)
from serial.tools import list_ports

from config import BUTTON_COUNT
from gui import theme
from gui.widgets import ComboBox

LOG_LINES = 300
USED_PINS = "GP2–GP9"
FREE_PINS = "GP0–GP1, GP10–GP22, GP26–GP28"

# (VID, PID) → как называть плату (см. PICO_USB_IDS в device.py)
BOARD_NAMES = {
    0x2E8A: "Raspberry Pi Pico (RP2040)",
    0x239A: "Raspberry Pi Pico (RP2040) · Adafruit TinyUSB",
}


def _label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    label = QLabel(text)
    if name:
        label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


def port_info(port: str) -> tuple[str, str]:
    """(плата, подробности VID:PID) для COM-порта; пусто, если порт не найден."""
    for info in list_ports.comports():
        if info.device == port:
            board = BOARD_NAMES.get(info.vid or 0, info.description or "USB-устройство")
            ids = f"VID {info.vid:04X} · PID {info.pid:04X}" if info.vid is not None else ""
            return board, ids
    return "", ""


class Card(QFrame):
    """Карточка раздела: заголовок, справа — подпись/метка, ниже — содержимое."""

    def __init__(self, title: str, aside: Optional[QWidget] = None):
        super().__init__()
        self.setObjectName("DeviceCard")
        head = QHBoxLayout()
        head.addWidget(_label(title, "CardTitle"))
        head.addStretch()
        if aside is not None:
            head.addWidget(aside)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 18, 18, 18)
        self.body.setSpacing(12)
        self.body.addLayout(head)


class InfoRows(QWidget):
    """Строки «название — значение» с разделителями."""

    def __init__(self):
        super().__init__()
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self._values: dict[str, QLabel] = {}

    def add(self, key: str, name: str, value: str = "", mono: bool = False, muted: bool = False) -> QLabel:
        row = QWidget()
        row.setObjectName("InfoRow")
        row.setAttribute(Qt.WA_StyledBackground)
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 9, 0, 9)
        line.addWidget(_label(name, "InfoName"))
        line.addStretch()
        label = _label(value, "InfoValueMono" if mono else "InfoValueMuted" if muted else "InfoValue")
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        line.addWidget(label)
        self._layout.addWidget(row)
        self._values[key] = label
        return label

    def add_widget(self, name: str, widget: QWidget) -> None:
        row = QWidget()
        row.setObjectName("InfoRow")
        row.setAttribute(Qt.WA_StyledBackground)
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 5, 0, 5)
        line.addWidget(_label(name, "InfoName"))
        line.addStretch()
        line.addWidget(widget)
        self._layout.addWidget(row)

    def set(self, key: str, value: str, tooltip: str = "") -> None:
        self._values[key].setText(value)
        self._values[key].setToolTip(tooltip)


class PortCombo(ComboBox):
    """«Авто» + COM-порты; список обновляется при каждом открытии (USB могли вставить/вынуть)."""

    def __init__(self):
        super().__init__()
        self.setObjectName("PortCombo")
        self.setSizeAdjustPolicy(ComboBox.AdjustToContents)   # компактно справа, как в макете
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def fill(self, chosen: str) -> None:
        self.blockSignals(True)
        self.clear()
        self.addItem("Авто — Pico по USB", "")
        devices = []
        for info in sorted(list_ports.comports(), key=lambda i: i.device):
            if info.vid in BOARD_NAMES:
                short = "Pico"
            else:   # «Стандартный последовательный порт (COM3)» → без хвоста, коротко
                short = (info.description or "USB").split(" (")[0][:22]
            self.addItem(f"{info.device} · {short}", info.device)
            self.setItemData(self.count() - 1, BOARD_NAMES.get(info.vid or 0, info.description), Qt.ToolTipRole)
            devices.append(info.device)
        if chosen and chosen not in devices:          # выбранный порт сейчас не подключён
            self.addItem(f"{chosen} · не найден", chosen)
        self.setCurrentIndex(max(0, self.findData(chosen)))
        self.blockSignals(False)

    def showPopup(self) -> None:
        self.fill(self.currentData() or "")
        super().showPopup()


class TestGrid(QWidget):
    """Плитки 1–8: нажатая — акцентом."""

    TILE, GAP = 56, 8

    def __init__(self):
        super().__init__()
        self._pressed: set[int] = set()
        self.setFixedSize(4 * self.TILE + 3 * self.GAP, 2 * self.TILE + self.GAP)
        self._font = QFont()
        self._font.setFamilies(theme.MONO_FAMILIES)
        self._font.setPixelSize(13)

    def set_pressed(self, number: int, pressed: bool) -> None:
        (self._pressed.add if pressed else self._pressed.discard)(number)
        self.update()

    def clear(self) -> None:
        self._pressed.clear()
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(self._font)
        for i in range(BUTTON_COUNT):
            number = i + 1
            row, col = divmod(i, 4)
            rect = QRectF(col * (self.TILE + self.GAP) + 0.5, row * (self.TILE + self.GAP) + 0.5,
                          self.TILE - 1, self.TILE - 1)
            on = number in self._pressed
            p.setPen(QPen(QColor(theme.ACCENT if on else theme.BORDER_FIELD), 1))
            p.setBrush(QColor(theme.ACCENT if on else theme.BG_SELECTED))
            p.drawRoundedRect(rect, 9, 9)
            p.setPen(QColor(theme.ON_ACCENT if on else theme.TEXT_2))
            p.drawText(rect, Qt.AlignCenter, str(number))
        p.end()


class DevicePage(QWidget):
    reconnect_requested = Signal()
    suppress_changed = Signal(bool)    # True — не выполнять действия (идёт тест)

    port_chosen = Signal(str)          # "" — авто, иначе COM-порт

    def __init__(self, get_busy_port: Callable[[], Optional[str]] = lambda: None, chosen_port: str = ""):
        super().__init__()
        self._get_busy_port = get_busy_port
        self._chosen_port = chosen_port
        self._port: Optional[str] = None
        self._log: deque[str] = deque(maxlen=LOG_LINES)
        self._pressed_at: dict[int, float] = {}
        self._suppress = False
        self._window_watched = False

        # --- шапка ---
        header = QWidget()
        header.setObjectName("PageHeader")
        header.setAttribute(Qt.WA_StyledBackground)
        header.setFixedHeight(77)
        reconnect = QPushButton("Переподключить")
        reconnect.setObjectName("DialogButton")
        reconnect.setCursor(Qt.PointingHandCursor)
        reconnect.setToolTip("Закрыть порт и подключиться к Pico заново")
        reconnect.clicked.connect(self._on_reconnect)
        head = QHBoxLayout(header)
        head.setContentsMargins(28, 18, 28, 18)
        head.addWidget(_label("Устройство", "PageTitle"))
        head.addStretch()
        head.addWidget(reconnect)

        # --- подключение ---
        self._status = QWidget()
        st = QHBoxLayout(self._status)
        st.setContentsMargins(0, 0, 0, 0)
        st.setSpacing(7)
        self._status_dot = QLabel()
        self._status_dot.setFixedSize(7, 7)
        self._status_text = _label(name="CardAside")
        st.addWidget(self._status_dot)
        st.addWidget(self._status_text)
        connection = Card("Подключение", self._status)
        self._info = InfoRows()
        self._info.add("board", "Плата")
        self._port_combo = PortCombo()
        self._port_combo.fill(chosen_port)
        self._port_combo.activated.connect(self._on_port_chosen)
        self._info.add_widget("COM-порт", self._port_combo)
        self._info.add("interfaces", "Интерфейсы", "COM — события кнопок")
        self._info.add("reconnect", "Переподключение", "автоматически, каждые 2 с")
        connection.body.addWidget(self._info)
        self._hint = _label(name="Note", wrap=True)
        connection.body.addWidget(self._hint)

        # --- тест кнопок ---
        self._test_state = _label(name="CardAside")
        self._test_state.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        # текст меняется — место сразу под длинный вариант, иначе обрезается
        self._test_state.setMinimumWidth(self._test_state.fontMetrics().horizontalAdvance("Действия не выполняются") + 24)
        test = Card("Тест кнопок", self._test_state)
        self._grid = TestGrid()
        grid_row = QHBoxLayout()
        grid_row.addWidget(self._grid)
        grid_row.addStretch()
        test.body.addLayout(grid_row)
        self._log_view = QPlainTextEdit()
        self._log_view.setObjectName("EventLog")
        self._log_view.setReadOnly(True)
        self._log_view.setMinimumHeight(150)
        self._log_view.setPlaceholderText("Нажмите кнопку на устройстве — событие появится здесь")
        test.body.addWidget(self._log_view)
        self._no_actions = QCheckBox("Не выполнять действия, пока открыт этот раздел")
        self._no_actions.setChecked(True)
        self._no_actions.setToolTip("Свернули окно или ушли в другой раздел — кнопки снова работают как обычно")
        self._no_actions.toggled.connect(self._update_suppress)
        clear = QPushButton("Очистить журнал")
        clear.setObjectName("LinkButton")
        clear.setCursor(Qt.PointingHandCursor)
        clear.clicked.connect(self._clear_log)
        bottom = QHBoxLayout()
        bottom.addWidget(self._no_actions)
        bottom.addStretch()
        bottom.addWidget(clear)
        test.body.addLayout(bottom)

        # --- подсветка / память / прошивка: пока сведения ---
        light = Card("Подсветка", _label("позже", "PickerSoon"))
        light.body.addWidget(_label("На макете v0 светодиодов нет. В финальной версии — адресные WS2812B под "
                                    "кнопками: яркость, гасить во сне, мигать при смене пресета.", "Note", wrap=True))

        memory = Card("Память устройства", _label("позже", "PickerSoon"))
        mem_info = InfoRows()
        mem_info.add("mode", "Работают без программы", "нет — нужна HID-прошивка (режим KEY)", muted=True)
        mem_info.add("used", "Кнопки", USED_PINS, mono=True)
        mem_info.add("free", "Свободные пины (энкодеры)", FREE_PINS, mono=True)
        memory.body.addWidget(mem_info)

        firmware = Card("Прошивка", _label("позже", "PickerSoon"))
        firmware.body.addWidget(_label("Версию прошивка пока не сообщает. Обновление — файлом .uf2: Pico в режиме "
                                       "BOOTSEL видна как флешка; из программы — на следующих этапах.",
                                       "Note", wrap=True))

        # --- раскладка: две колонки карточек ---
        left = QVBoxLayout()
        left.setSpacing(16)
        left.addWidget(connection)
        left.addWidget(test)
        left.addStretch()
        right = QVBoxLayout()
        right.setSpacing(16)
        right.addWidget(light)
        right.addWidget(memory)
        right.addWidget(firmware)
        right.addStretch()
        columns = QHBoxLayout()
        columns.setSpacing(16)
        columns.addLayout(left, 1)
        columns.addLayout(right, 1)
        content = QWidget()
        content.setObjectName("PresetsList")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(28, 24, 28, 24)
        cl.addLayout(columns)
        scroll = QScrollArea()
        scroll.setObjectName("PresetsScroll")
        scroll.setWidget(content)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addWidget(scroll, 1)

        # «Порт занят» DeviceReader только запоминает — опрашиваем, пока нет связи.
        self._busy_timer = QTimer(self)
        self._busy_timer.timeout.connect(self._refresh_status)
        self._busy_timer.start(1000)

        self.set_port(None)
        self._update_suppress()

    # --- события извне ---

    def set_port(self, port: Optional[str]) -> None:
        if port != self._port:
            if port:
                self._add_log(f"подключено · {port}")
            elif self._port:
                self._add_log("связь потеряна")
                self._grid.clear()
                self._pressed_at.clear()
        self._port = port
        self._refresh_status()

    def on_button_event(self, number: int, pressed: bool) -> None:
        self._grid.set_pressed(number, pressed)
        if pressed:
            self._pressed_at[number] = time.monotonic()
            self._add_log(f"кнопка {number}  нажата")
        else:
            started = self._pressed_at.pop(number, None)
            held = f" · {int((time.monotonic() - started) * 1000)} мс" if started else ""
            self._add_log(f"кнопка {number}  отпущена{held}")

    @property
    def suppressing(self) -> bool:
        return self._suppress

    # --- показ ---

    def _refresh_status(self) -> None:
        busy = self._get_busy_port() if self._port is None else None
        if self._port:
            color, text = theme.OK, f"Подключено · {self._port}"
            board, ids = port_info(self._port)
            self._info.set("board", board or "Raspberry Pi Pico", ids)
            self._hint.setText("")
        elif busy:
            color, text = theme.WARN, "Порт занят"
            self._info.set("board", "найдена")
            self._hint.setText(f"{busy} открыт другой программой — закройте монитор порта Arduino IDE или второй "
                               "экземпляр программы. Подключусь сам, как только порт освободится.")
        elif self._chosen_port:
            color, text = theme.TEXT_3, f"Жду {self._chosen_port}…"
            self._info.set("board", "не найдена")
            self._hint.setText(f"Выбран порт {self._chosen_port}, сейчас его нет. Подключите устройство или "
                               "верните «Авто» — тогда Pico найдётся сама по USB.")
        else:
            color, text = theme.TEXT_3, "Ищу Pico…"
            self._info.set("board", "не найдена")
            self._hint.setText("Ищу плату по USB (VID 2E8A или 239A:CAFE) каждые 2 с. Проверьте кабель: "
                               "он должен передавать данные, а не только питание.")
        self._hint.setVisible(bool(self._hint.text()))
        self._status_dot.setStyleSheet(f"background: {color}; border-radius: 3px;")
        self._status_text.setText(text)

    def _add_log(self, text: str) -> None:
        self._log.appendleft(f"{datetime.now():%H:%M:%S}  {text}")   # новые сверху
        self._log_view.setPlainText("\n".join(self._log))

    def _clear_log(self) -> None:
        self._log.clear()
        self._log_view.clear()

    def _on_port_chosen(self, index: int) -> None:
        port = self._port_combo.itemData(index) or ""
        if port == self._chosen_port:
            return
        self._chosen_port = port
        self._add_log(f"порт: {port or 'авто'}")
        self.port_chosen.emit(port)
        self._refresh_status()

    def _on_reconnect(self) -> None:
        self._add_log("переподключаюсь…")
        self.reconnect_requested.emit()

    # --- «действия не выполняются» только пока раздел реально на экране ---

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._window_watched:
            self.window().installEventFilter(self)
            self._window_watched = True
        self._update_suppress()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._update_suppress()

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() in (QEvent.WindowStateChange, QEvent.Hide, QEvent.Show):
            QTimer.singleShot(0, self._update_suppress)
        return False

    def _update_suppress(self) -> None:
        on_screen = self.isVisible() and not self.window().isMinimized()
        suppress = self._no_actions.isChecked() and on_screen
        self._test_state.setText("Действия не выполняются" if suppress else "Действия выполняются")
        if suppress != self._suppress:
            self._suppress = suppress
            self.suppress_changed.emit(suppress)
