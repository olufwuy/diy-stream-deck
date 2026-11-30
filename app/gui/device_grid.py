"""Превью устройства 2×4: рамка, плитки кнопок, выбор кнопки и подсветка реальных нажатий.

Рисуется одним виджетом (QPainter), чтобы плитки оставались квадратными при любой ширине окна.
Размеры — из Main.dc.html: рамка до 560 px, отступы 18/24/26, зазор 14, скругление плитки 14.
"""

from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QMouseEvent, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from config import BUTTON_COUNT
from gui import icons, theme
from gui.describe import ButtonView

COLUMNS = 4
MAX_WIDTH = 560
PAD_TOP, PAD_SIDE, PAD_BOTTOM = 18, 24, 26
HANDLE_H, HANDLE_GAP = 5, 18
GAP = 14

FRAME_BG = "#0A0B0D"
FRAME_BORDER = "#23262B"
HANDLE = "#1E2126"
TILE_HOVER = "#1E2126"
TILE_PRESSED = "#262A31"
BADGE_BORDER = "#33383F"


def _with_alpha(color: str, alpha: int) -> QColor:
    result = QColor(color)
    result.setAlpha(alpha)
    return result


class DeviceGrid(QWidget):
    selected = Signal(int)   # номер выбранной кнопки 1..8

    def __init__(self):
        super().__init__()
        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setMouseTracking(True)
        self._views = [ButtonView(n, assigned=False) for n in range(1, BUTTON_COUNT + 1)]
        self._selected = 1
        self._pressed: set[int] = set()
        self._hover: Optional[int] = None
        self._pixmaps: dict[tuple[str, str, int], QPixmap] = {}
        self._label_font = theme.ui_font(12)
        self._badge_font = theme.ui_font(9)
        self._badge_font.setFamilies(theme.MONO_FAMILIES)

    # --- данные ---

    def set_views(self, views: list[ButtonView]) -> None:
        self._views = views
        self.update()

    def set_selected(self, number: int) -> None:
        self._selected = number
        self.update()

    def set_pressed(self, number: int, pressed: bool) -> None:
        if pressed:
            self._pressed.add(number)
        else:
            self._pressed.discard(number)
        self.update()

    def clear_pressed(self) -> None:
        self._pressed.clear()
        self.update()

    # --- размеры ---

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        width = min(width, MAX_WIDTH)
        tile = (width - 2 * PAD_SIDE - (COLUMNS - 1) * GAP) / COLUMNS
        return int(PAD_TOP + HANDLE_H + HANDLE_GAP + 2 * tile + GAP + PAD_BOTTOM) + 1

    def sizeHint(self) -> QSize:
        return QSize(MAX_WIDTH, self.heightForWidth(MAX_WIDTH))

    def minimumSizeHint(self) -> QSize:
        return QSize(320, self.heightForWidth(320))

    def _frame_rect(self) -> QRectF:
        width = min(self.width(), MAX_WIDTH) - 1
        return QRectF((self.width() - width) / 2, 0.5, width, self.heightForWidth(int(width)) - 1)

    def _tile_rects(self) -> list[QRectF]:
        frame = self._frame_rect()
        tile = (frame.width() - 2 * PAD_SIDE - (COLUMNS - 1) * GAP) / COLUMNS
        top = frame.top() + PAD_TOP + HANDLE_H + HANDLE_GAP
        rects = []
        for i in range(BUTTON_COUNT):
            row, col = divmod(i, COLUMNS)
            rects.append(QRectF(frame.left() + PAD_SIDE + col * (tile + GAP), top + row * (tile + GAP), tile, tile))
        return rects

    def _tile_at(self, pos: QPointF) -> Optional[int]:
        for i, rect in enumerate(self._tile_rects()):
            if rect.contains(pos):
                return i + 1
        return None

    # --- мышь ---

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        hover = self._tile_at(event.position())
        if hover != self._hover:
            self._hover = hover
            self.setCursor(Qt.PointingHandCursor if hover else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, event) -> None:
        self._hover = None
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        number = self._tile_at(event.position())
        if event.button() == Qt.LeftButton and number:
            self.set_selected(number)
            self.selected.emit(number)

    # --- рисование ---

    def _icon(self, name: str, color: str, size: int) -> QPixmap:
        key = (name, color, size)
        if key not in self._pixmaps:
            self._pixmaps[key] = icons.render_svg(icons.TILE_ICONS.get(name, icons.TILE_ICONS["empty"]), size, color)
        return self._pixmaps[key]

    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        frame = self._frame_rect()
        p.setPen(QPen(QColor(FRAME_BORDER), 1))
        p.setBrush(QColor(FRAME_BG))
        p.drawRoundedRect(frame, 24, 24)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(HANDLE))
        p.drawRoundedRect(QRectF(frame.center().x() - 20, frame.top() + PAD_TOP, 40, HANDLE_H), 3, 3)

        rects = self._tile_rects()
        for view, rect in zip(self._views, rects):      # сначала всё свечение, потом плитки поверх
            self._paint_glow(p, view, rect)
        for view, rect in zip(self._views, rects):
            self._paint_tile(p, view, rect)
        p.end()

    def _paint_glow(self, p: QPainter, view: ButtonView, rect: QRectF) -> None:
        pressed = view.number in self._pressed
        color = view.color or (theme.ACCENT if pressed else None)
        if not color:
            return
        p.setPen(Qt.NoPen)
        # Мягкая тень цвета подсветки, как box-shadow «0 14px 30px -16px» в макете;
        # при нажатии — сильнее и вокруг всей плитки.
        steps, spread, shift, alpha = (10, 14, 0, 22) if pressed else (8, 6, 10, 12)
        for i in range(steps):
            grow = spread * (i + 1) / steps
            glow = rect.adjusted(-grow + (0 if pressed else 10), -grow + shift, grow - (0 if pressed else 10), grow + shift)
            p.setBrush(_with_alpha(color, alpha))
            p.drawRoundedRect(glow, 14 + grow, 14 + grow)

    def _paint_tile(self, p: QPainter, view: ButtonView, rect: QRectF) -> None:
        pressed = view.number in self._pressed
        hover = view.number == self._hover

        background = TILE_PRESSED if pressed else TILE_HOVER if hover else theme.BG_FIELD
        border = QPen(QColor(view.color or theme.ACCENT), 1.5) if pressed else QPen(QColor(theme.BORDER_FIELD), 1)
        p.setPen(border)
        p.setBrush(QColor(background))
        p.drawRoundedRect(rect, 14, 14)

        if view.number == self._selected:
            p.setPen(QPen(QColor(theme.ACCENT), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(-4, -4, 4, 4), 17, 17)

        # иконка + подпись по центру; на мелких плитках (узкое окно) всё компактнее
        small = rect.width() < 96
        icon_size, gap = (20, 4) if small else (28, 8)
        strip_y = rect.bottom() - (7 if small else 11)
        metrics = QFontMetrics(self._label_font)
        block = icon_size + gap + metrics.height()
        top = rect.center().y() - block / 2 - (3 if small and view.color else 0)
        icon_color = theme.TEXT if view.assigned else theme.TEXT_3
        pixmap = self._icon(view.icon, icon_color, icon_size)
        p.drawPixmap(QPointF(rect.center().x() - icon_size / 2, top), pixmap)

        p.setFont(self._label_font)
        p.setPen(QColor(theme.TEXT_2 if view.assigned else theme.TEXT_3))
        text = metrics.elidedText(view.title, Qt.ElideRight, int(rect.width() - 16))
        p.drawText(QRectF(rect.left() + 8, top + icon_size + gap, rect.width() - 16, metrics.height()),
                   Qt.AlignHCenter | Qt.AlignTop, text)

        if view.color:   # полоска цвета подсветки внизу
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(view.color))
            p.drawRoundedRect(QRectF(rect.center().x() - 9, strip_y, 18, 3), 1.5, 1.5)

        if view.mode == "key" and not small:   # метка KEY — работает без программы
            p.setFont(self._badge_font)
            badge = QRectF(rect.right() - 8 - 28, rect.top() + 8, 28, 15)
            p.setPen(QPen(QColor(BADGE_BORDER), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(badge, 4, 4)
            p.setPen(QColor(theme.TEXT_3))
            p.drawText(badge, Qt.AlignCenter, "KEY")
