"""Превью устройства 2×4: рамка, плитки кнопок, выбор кнопки и подсветка реальных нажатий.

Цвет подсветки показывается только полоской внизу плитки (свечение под плиткой убрано по решению 30.11.2026).

Рисуется одним виджетом (QPainter), чтобы плитки оставались квадратными при любой ширине окна.
Размеры — из Main.dc.html: рамка до 560 px, отступы 18/24/26, зазор 14, скругление плитки 14.
"""

from typing import Optional

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetrics, QMouseEvent, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QSizePolicy, QWidget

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

# Перенос плитки — в стиле переноса шагов макроса (macros_page): та же кривая, «посадка» 150 мс и тень.
LIFT_MS = 120        # подъём плитки под курсор; 0 — без анимации
SETTLE_MS = 150      # посадка в цель / возврат на место; 0 — без анимации
LIFT_SCALE = 1.05
SHADOW_BLUR = 24
SHADOW_DY = 6


class DeviceGrid(QWidget):
    selected = Signal(int)   # номер выбранной кнопки 1..8
    swapped = Signal(int, int)   # перетащили плитку: откуда → куда (1..8)

    def __init__(self):
        super().__init__()
        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)   # иначе setFocus при переносе не ловит Esc
        self.swap_enabled = True             # False — плитки не перетаскиваются (нет пресета, ошибка конфига)
        self._views = [ButtonView(n, assigned=False) for n in range(1, BUTTON_COUNT + 1)]
        self._selected = 1
        self._pressed: set[int] = set()
        self._hover: Optional[int] = None
        self._press_pos: Optional[QPointF] = None   # где нажали левой кнопкой на плитке
        self._drag_from: Optional[int] = None
        self._dragging = False
        self._cursor = QPointF()
        self._grab = QPointF()         # смещение точки захвата от левого верхнего угла плитки
        self._lift = 0.0               # 0..1: насколько плитка поднята
        self._lift_anim = self._make_anim(self._set_lift)
        # «полёт» после отпускания: [(слот, откуда QRectF, куда слот, масштаб от, подъём от)], прогресс 0..1
        self._fly: list[tuple[int, QRectF, int, float, float]] = []
        self._fly_t = 1.0
        self._fly_anim = self._make_anim(self._set_fly_t)
        self._pixmaps: dict[tuple[str, str, int], QPixmap] = {}
        self._label_font = theme.ui_font(12)
        self._badge_font = theme.ui_font(9)
        self._badge_font.setFamilies(theme.MONO_FAMILIES)

    def _make_anim(self, setter) -> QVariantAnimation:
        anim = QVariantAnimation(self)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.valueChanged.connect(setter)
        return anim

    def _run(self, anim: QVariantAnimation, ms: int, start: float, end: float, setter) -> None:
        anim.stop()
        if ms <= 0 or not self.isVisible():
            setter(end)
            return
        anim.setDuration(ms)
        anim.setStartValue(start)
        anim.setEndValue(end)
        anim.start()

    def _set_lift(self, value) -> None:
        self._lift = float(value)
        self.update()

    def _set_fly_t(self, value) -> None:
        self._fly_t = float(value)
        if self._fly_t >= 1.0:
            self._fly = []
        self.update()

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

    def _lifted_rect(self) -> QRectF:
        base = self._tile_rects()[self._drag_from - 1]
        return QRectF(self._cursor - self._grab, base.size())

    def _end_drag(self, swap_to: Optional[int] = None) -> None:
        """Конец переноса. swap_to — цель: поднятая плитка садится в неё, а цель летит в гнездо; иначе — возврат.

        Вызывающий эмитит swapped сразу после: к первой отрисовке views уже новые, поэтому после обмена
        в слоте цели лежит содержимое поднятой плитки, а в слоте источника — содержимое цели."""
        if self._dragging:
            self.setCursor(Qt.PointingHandCursor if self._hover else Qt.ArrowCursor)
            source, rect = self._drag_from, self._lifted_rect()
            scale = 1 + (LIFT_SCALE - 1) * self._lift
            if swap_to:
                rects = self._tile_rects()
                self._fly = [(swap_to, rect, swap_to, scale, self._lift),
                             (source, rects[swap_to - 1], source, 1.0, 0.0)]
            else:
                self._fly = [(source, rect, source, scale, self._lift)]
            self._run(self._fly_anim, SETTLE_MS, 0.0, 1.0, self._set_fly_t)
        self._lift_anim.stop()
        self._lift = 0.0
        self._press_pos = self._drag_from = None
        self._dragging = False
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.swap_enabled and self._drag_from and not self._dragging and self._press_pos is not None and \
                (event.position() - self._press_pos).manhattanLength() > QApplication.startDragDistance():
            self._dragging = True
            self._fly, self._fly_t = [], 1.0
            self._fly_anim.stop()
            rect = self._tile_rects()[self._drag_from - 1]
            self._grab = self._press_pos - rect.topLeft()
            self._cursor = event.position()
            self.setFocus()   # чтобы поймать Esc
            self.setCursor(Qt.ClosedHandCursor)
            self._run(self._lift_anim, LIFT_MS, 0.0, 1.0, self._set_lift)
        self._cursor = event.position()
        if self._dragging:
            self.update()
        hover = self._tile_at(event.position())
        if hover != self._hover:
            self._hover = hover
            if not self._dragging:
                self.setCursor(Qt.PointingHandCursor if hover else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, event) -> None:
        self._hover = None
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        number = self._tile_at(event.position())
        if event.button() == Qt.LeftButton and number:
            self._press_pos, self._drag_from = event.position(), number
            self.set_selected(number)
            self.selected.emit(number)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.LeftButton:   # правая/средняя во время перетаскивания левой — не бросаем
            return
        source, target = self._drag_from, self._tile_at(event.position())
        was_dragging = self._dragging
        swap = bool(was_dragging and source and target and target != source)
        self._end_drag(target if swap else None)
        if swap:
            self.swapped.emit(source, target)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape and self._dragging:
            self._end_drag()
        else:
            super().keyPressEvent(event)

    def focusOutEvent(self, event) -> None:
        self._end_drag()
        super().focusOutEvent(event)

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
        flying = {slot for slot, *_ in self._fly}
        if self._dragging:
            flying.add(self._drag_from)
        for view, rect in zip(self._views, rects):
            if view.number in flying:
                self._paint_socket(p, rect)
            else:
                self._paint_tile(p, view, rect)
        if self._dragging:   # поднятая плитка под курсором
            self._paint_lifted(p, self._views[self._drag_from - 1], self._lifted_rect(),
                               1 + (LIFT_SCALE - 1) * self._lift, self._lift)
        for slot, start, dest, scale, lift in self._fly:
            t = self._fly_t
            end = rects[dest - 1]
            rect = QRectF(start.topLeft() + (end.topLeft() - start.topLeft()) * t, end.size())
            self._paint_lifted(p, self._views[slot - 1], rect, scale + (1 - scale) * t, lift * (1 - t))
        p.end()

    def _paint_socket(self, p: QPainter, rect: QRectF) -> None:
        p.setPen(QPen(QColor(theme.ACCENT), 1, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, 14, 14)

    def _paint_lifted(self, p: QPainter, view: ButtonView, rect: QRectF, scale: float, lift: float) -> None:
        p.save()
        center = rect.center()
        p.translate(center)
        p.scale(scale, scale)
        p.translate(-center)
        shadow = QColor(theme.DRAG_SHADOW)   # мягкая тень слоями: чем выше подъём, тем она заметнее
        alpha, layers = shadow.alphaF(), 6
        p.setPen(Qt.NoPen)
        for i in range(layers):
            grow = SHADOW_BLUR / 2 * (i + 1) / layers
            shadow.setAlphaF(alpha * lift * 0.5 / layers)
            p.setBrush(shadow)
            p.drawRoundedRect(rect.adjusted(-grow, -grow, grow, grow).translated(0, SHADOW_DY * lift), 14 + grow, 14 + grow)
        self._paint_tile(p, view, rect, flying=True)
        p.restore()

    def _paint_tile(self, p: QPainter, view: ButtonView, rect: QRectF, flying: bool = False) -> None:
        pressed = view.number in self._pressed
        hover = view.number == self._hover and not flying
        drag_target = self._dragging and hover and view.number != self._drag_from
        background = TILE_PRESSED if pressed else TILE_HOVER if hover else theme.BG_FIELD
        # Нажатая кнопка — светлее фон и рамка цвета подсветки (без свечения вокруг).
        # Без цвета — нейтральная светлая рамка, чтобы не путать с обводкой выбранной плитки (акцент).
        border = QPen(QColor(view.color or theme.TEXT_3), 2) if pressed else QPen(QColor(theme.BORDER_FIELD), 1)
        p.setPen(border)
        p.setBrush(QColor(background))
        p.drawRoundedRect(rect, 14, 14)

        if (view.number == self._selected and not flying) or drag_target:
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
