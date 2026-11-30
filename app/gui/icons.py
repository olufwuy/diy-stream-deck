"""Линейные SVG-иконки из макета (docs/design/source/*.dc.html) → QIcon / QPixmap.

В SVG цвет задан как currentColor — при отрисовке подставляем нужный.
"""

import math

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from gui import theme

_LINE = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
         'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{}</svg>')

ICONS = {
    "buttons": _LINE.format('<rect x="3.5" y="3.5" width="7" height="7" rx="1.5"/>'
                            '<rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/>'
                            '<rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/>'
                            '<rect x="13.5" y="13.5" width="7" height="7" rx="1.5"/>'),
    "presets": _LINE.format('<path d="M12 3 3 8l9 5 9-5-9-5Z"/><path d="m3 13 9 5 9-5"/>'),
    "integrations": _LINE.format('<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0V8ZM12 17v4"/>'),
    "device": _LINE.format('<rect x="6" y="6" width="12" height="12" rx="2"/>'
                           '<path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>'),
    "settings": _LINE.format('<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12"/>'
                             '<circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/>'
                             '<circle cx="18" cy="18" r="2"/>'),
}

# Логотип из заголовка окна макета: сетка 2×2, левая верхняя — акцентом.
LOGO = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        f'<rect x="1" y="1" width="6" height="6" rx="1.5" fill="{theme.ACCENT}"/>'
        '<rect x="9" y="1" width="6" height="6" rx="1.5" fill="#3A3F47"/>'
        '<rect x="1" y="9" width="6" height="6" rx="1.5" fill="#3A3F47"/>'
        '<rect x="9" y="9" width="6" height="6" rx="1.5" fill="#3A3F47"/></svg>')


def _scale() -> int:
    """Во сколько раз рисовать крупнее, чтобы было чётко на экранах с масштабом 125–200%."""
    app = QGuiApplication.instance()
    ratio = app.devicePixelRatio() if app else 1.0
    return max(2, math.ceil(ratio))


def render_svg(svg: str, size: int, color: str | None = None) -> QPixmap:
    if color:
        svg = svg.replace("currentColor", color)
    scale = _scale()
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, size * scale, size * scale))
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    return pixmap


def icon(name: str, size: int = 18, color: str = theme.TEXT_2, active_color: str = theme.TEXT) -> QIcon:
    """Иконка с двумя цветами: обычный и для наведения/выбранного состояния."""
    svg = ICONS[name]
    normal, active = render_svg(svg, size, color), render_svg(svg, size, active_color)
    result = QIcon()
    result.addPixmap(normal, QIcon.Normal, QIcon.Off)
    result.addPixmap(active, QIcon.Active, QIcon.Off)
    result.addPixmap(active, QIcon.Normal, QIcon.On)
    result.addPixmap(active, QIcon.Active, QIcon.On)
    return result


def logo_icon() -> QIcon:
    result = QIcon()
    for size in (16, 24, 32, 48, 64, 256):
        result.addPixmap(render_svg(LOGO, size))
    return result


def tray_pixmap(status_color: str) -> QPixmap:
    """Иконка трея: скруглённый «стримдек» цвета статуса с сеткой кнопок 2×4 (как была в pystray)."""
    size = 64
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(status_color))
    painter.drawRoundedRect(QRectF(2, 10, 60, 44), 9, 9)
    painter.setBrush(QColor(theme.BG))
    cell, gap, left, top = 10, 4, 8, 17
    for row in range(2):
        for col in range(4):
            painter.drawRoundedRect(QRectF(left + col * (cell + gap), top + row * (cell + gap), cell, cell), 2, 2)
    painter.end()
    return pixmap
