"""Линейные SVG-иконки из макета (docs/design/source/*.dc.html) → QIcon / QPixmap.

В SVG цвет задан как currentColor — при отрисовке подставляем нужный.
"""

import math

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from gui import theme

LINE = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
         'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{}</svg>')

ICONS = {
    "buttons": LINE.format('<rect x="3.5" y="3.5" width="7" height="7" rx="1.5"/>'
                            '<rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/>'
                            '<rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/>'
                            '<rect x="13.5" y="13.5" width="7" height="7" rx="1.5"/>'),
    "presets": LINE.format('<path d="M12 3 3 8l9 5 9-5-9-5Z"/><path d="m3 13 9 5 9-5"/>'),
    "macros": LINE.format('<path d="M4 6h11M4 11h11M4 16h6"/><path d="m15 14 5 3-5 3v-6Z"/>'),
    "integrations": LINE.format('<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0V8ZM12 17v4"/>'),
    "device": LINE.format('<rect x="6" y="6" width="12" height="12" rx="2"/>'
                           '<path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>'),
    "settings": LINE.format('<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12"/>'
                             '<circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/>'
                             '<circle cx="18" cy="18" r="2"/>'),
    "sidebar": LINE.format('<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M9.5 4.5v15"/>'),
    "trash": LINE.format('<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>'),
}

# Иконки плиток кнопок. Первые — из макета (Main.dc.html), остальные дорисованы в том же стиле.
# Имя можно указать в config.json полем "icon"; без него иконка подбирается по действию.
_TILE = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
         'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{}</svg>')
TILE_ICONS = {
    "mic_off": _TILE.format('<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3M4 4l16 16"/>'),
    "headphones": _TILE.format('<path d="M4 14v-2a8 8 0 0 1 16 0v2"/><rect x="3" y="14" width="4" height="6" rx="1.5"/>'
                               '<rect x="17" y="14" width="4" height="6" rx="1.5"/>'),
    "broadcast": _TILE.format('<circle cx="12" cy="12" r="2"/><path d="M8.5 8.5a5 5 0 0 0 0 7M15.5 8.5a5 5 0 0 1 0 7'
                              'M5.6 5.6a9 9 0 0 0 0 12.8M18.4 5.6a9 9 0 0 1 0 12.8"/>'),
    "record": _TILE.format('<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.5" fill="currentColor"/>'),
    "gamepad": _TILE.format('<path d="M7 8h10a4 4 0 0 1 4 4v1a3 3 0 0 1-5.2 2L14 13h-4l-1.8 2A3 3 0 0 1 3 13v-1a4 4 0 0 1 4-4Z"/>'
                            '<path d="M8 10v3M6.5 11.5h3"/>'),
    "coffee": _TILE.format('<path d="M5 9h11v5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5V9Z"/>'
                           '<path d="M16 11h1.5a2.5 2.5 0 0 1 0 5H16M8 3v3M11 3v3"/>'),
    "play_pause": _TILE.format('<path d="M5 5l8 7-8 7V5Z"/><path d="M16 5v14M20 5v14"/>'),
    "refresh": _TILE.format('<path d="M4 12a8 8 0 0 1 14-5.3M20 12a8 8 0 0 1-14 5.3"/><path d="M18 3v4h-4M6 21v-4h4"/>'),
    "keyboard": _TILE.format('<rect x="2.5" y="6" width="19" height="12" rx="2"/>'
                             '<path d="M6.5 10h.01M10 10h.01M14 10h.01M17.5 10h.01M8 14h8"/>'),
    "next": _TILE.format('<path d="M5 5l9 7-9 7V5Z"/><path d="M18 5v14"/>'),
    "prev": _TILE.format('<path d="M19 5l-9 7 9 7V5Z"/><path d="M6 5v14"/>'),
    "volume": _TILE.format('<path d="M4 9v6h4l5 4V5L8 9H4Z"/><path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12"/>'),
    "volume_off": _TILE.format('<path d="M4 9v6h4l5 4V5L8 9H4Z"/><path d="m16 9.5 5 5M21 9.5l-5 5"/>'),
    "text": _TILE.format('<path d="M5 7V5h14v2M12 5v14M9 19h6"/>'),
    "macro": _TILE.format('<path d="M4 6h11M4 11h11M4 16h6"/><path d="m15 14 5 3-5 3v-6Z"/>'),
    "layers": _TILE.format('<path d="M12 3 3 8l9 5 9-5-9-5Z"/><path d="m3 13 9 5 9-5"/>'),
    "launch": _TILE.format('<rect x="3" y="4.5" width="18" height="15" rx="2"/><path d="M3 9h18M10 12.5l4 2.5-4 2.5v-5Z"/>'),
    "link": _TILE.format('<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/>'
                         '<path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>'),
    "empty": _TILE.format('<path d="M12 7v10M7 12h10"/>'),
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
    return icon_from_svg(ICONS[name], size, color, active_color)


def icon_from_svg(svg: str, size: int = 18, color: str = theme.TEXT_2, active_color: str = theme.TEXT) -> QIcon:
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
