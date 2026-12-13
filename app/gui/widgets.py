"""Общие мелкие виджеты: выпадающий список без колёсика, переключатель, кружок цвета, модальное окно."""

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen, QWheelEvent
from PySide6.QtWidgets import QAbstractButton, QComboBox, QDialog, QFrame, QScrollArea, QSpinBox, QWidget

from gui import theme

BACKDROP = QColor(6, 7, 9, 188)


class ComboBox(QComboBox):
    """Выпадающий список, который не меняет значение от колёсика мыши при наведении:
    прокрутка уходит родителю (панель листается дальше). В открытом списке колёсико работает как обычно."""

    def __init__(self, parent: QWidget = None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)   # не получать фокус от колёсика

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()


class SpinBox(QSpinBox):
    """Поле числа без колёсика при наведении — как ComboBox: прокрутка уходит панели."""

    def __init__(self, parent: QWidget = None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self.hasFocus():
            super().wheelEvent(event)     # в фокусе (кликнули в поле) — колёсико меняет значение
        else:
            event.ignore()


class Switch(QAbstractButton):
    """Переключатель как в макете: дорожка 40×24, акцент — включено."""

    def __init__(self, checked: bool = False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(40, 24)
        self.setCursor(Qt.PointingHandCursor)

    def sizeHint(self) -> QSize:
        return QSize(40, 24)

    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        on = self.isChecked()
        track = QColor(theme.ACCENT if on else "#33383F")
        if not self.isEnabled():
            track = track.darker(160)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 0, 40, 24), 12, 12)
        p.setBrush(QColor(theme.TEXT if self.isEnabled() else theme.TEXT_3))
        p.drawEllipse(QRectF(19 if on else 3, 3, 18, 18))
        p.end()


class Swatch(QWidget):
    """Кружок цвета; выбранный — с белой обводкой."""

    clicked = Signal(str)

    def __init__(self, color: str):
        super().__init__()
        self.color = color
        self.checked = False
        self.setFixedSize(30, 30)
        self.setCursor(Qt.PointingHandCursor)

    def set_checked(self, checked: bool) -> None:
        self.checked = checked
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self.isEnabled():
            self.clicked.emit(self.color)

    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.checked:
            p.setPen(QPen(QColor(theme.TEXT), 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QRectF(1, 1, 28, 28))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.color) if self.isEnabled() else QColor(self.color).darker(170))
        p.drawEllipse(QPointF(15, 15), 11, 11)
        p.end()


class ModalOverlay(QDialog):
    """Модальное окно поверх главного: затемняет его клиентскую область, карточка — по центру.
    Клик по затемнению мимо карточки или Esc — закрыть. Содержимое кладётся в self.card."""

    def __init__(self, parent: QWidget, card_size: QSize):
        """card_size — желаемый размер карточки; высота 0 — по содержимому."""
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        self._card_size = card_size

        window = parent.window()
        central = window.centralWidget() if hasattr(window, "centralWidget") else window
        self.setGeometry(QRect(central.mapToGlobal(central.rect().topLeft()), central.size()))

        self.card = QFrame(self)
        self.card.setObjectName("PickerCard")

    def resizeEvent(self, event) -> None:
        self._place_card()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._place_card()

    def _place_card(self) -> None:
        width = min(self._card_size.width(), self.width() - 48)
        wanted = self._card_size.height() or self.card.sizeHint().height()
        height = min(wanted, self.height() - 48)
        self.card.setGeometry((self.width() - width) // 2, (self.height() - height) // 2, width, height)

    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), BACKDROP)
        p.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if not self.card.geometry().contains(event.position().toPoint()):
            self.reject()


def keep_width(scroll: QScrollArea) -> None:
    """Ширина содержимого не зависит от полосы прокрутки: пока полоса скрыта, справа резервируется место под неё
    (иначе при появлении полосы viewport сужается и все карточки «прыгают»)."""
    bar = scroll.verticalScrollBar()

    def update(_min: int = 0, maximum: int = 0) -> None:
        scroll.setViewportMargins(0, 0, 0 if maximum > 0 else bar.sizeHint().width(), 0)

    bar.rangeChanged.connect(update)
    update(0, bar.maximum())
