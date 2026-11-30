"""Цвета, шрифты и стили (QSS) — по токенам из docs/design/README.md."""

import logging
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase

log = logging.getLogger("gui")

# --- токены ---------------------------------------------------------------
BG = "#111214"            # фон окна
BG_SIDEBAR = "#0C0D0F"    # боковое меню, заголовок окна
BG_CARD = "#16181B"       # карточки
BG_PANEL = "#141619"      # правая панель (инспектор)
BG_FIELD = "#1A1D21"      # поля ввода, плитки кнопок
BG_SELECTED = "#1C1F24"   # выделенный пункт меню
BG_SEGMENT = "#252930"    # активный сегмент
BORDER = "#22252A"
DIVIDER = "#1E2125"
BORDER_FIELD = "#2B2F35"

TEXT = "#ECEDEF"
TEXT_2 = "#A2A8B1"        # вторичный
TEXT_3 = "#7D848E"        # подписи

ACCENT = "#8EA6FF"
ACCENT_HOVER = "#B4C4FF"
ON_ACCENT = "#0F1012"

OK = "#5BD08A"
WARN = "#F5B84B"
ERROR = "#FF6B6B"

LIGHT_COLORS = ("#FF6B6B", "#F5B84B", "#5BD08A", "#5CC8F0", "#8EA6FF", "#A78BFA", "#ECEDEF")

# --- шрифты ---------------------------------------------------------------
# Inter и JetBrains Mono не стоят в Windows по умолчанию. Если положить их .ttf
# в app/gui/fonts/, они подхватятся; иначе — системные Segoe UI и Consolas.
FONTS_DIR = Path(__file__).with_name("fonts")
UI_FAMILIES = ["Inter", "Segoe UI Variable Text", "Segoe UI"]
MONO_FAMILIES = ["JetBrains Mono", "Cascadia Mono", "Consolas"]


def load_fonts() -> None:
    if not FONTS_DIR.is_dir():
        return
    for path in sorted(FONTS_DIR.glob("*.[ot]tf")):
        if QFontDatabase.addApplicationFont(str(path)) == -1:
            log.warning("Не удалось загрузить шрифт %s", path.name)


def ui_font(size: int = 14) -> QFont:
    font = QFont()
    font.setFamilies(UI_FAMILIES)
    font.setPixelSize(size)
    return font


def _css_families(families: list[str]) -> str:
    return ", ".join(f'"{f}"' for f in families)


UI_CSS = _css_families(UI_FAMILIES)
MONO_CSS = _css_families(MONO_FAMILIES)

# --- QSS ------------------------------------------------------------------
# objectName виджетов (#Sidebar, #NavButton…) задаются в window.py.
STYLESHEET = f"""
QWidget {{
    color: {TEXT};
    font-family: {UI_CSS};
    font-size: 14px;
}}
#Root {{ background: {BG}; }}

/* боковое меню */
#Sidebar {{
    background: {BG_SIDEBAR};
    border-right: 1px solid {DIVIDER};
}}
#NavButton {{
    text-align: left;
    min-height: 40px; max-height: 40px;
    padding: 0 12px;
    border: 0; border-radius: 8px;
    background: transparent;
    color: {TEXT_2};
}}
#NavButton:hover {{ background: {BG_CARD}; color: {TEXT}; }}
#NavButton:checked {{ background: {BG_SELECTED}; color: {TEXT}; font-weight: 500; }}
#NavButton:focus {{ outline: none; }}

#StatusCard {{
    border: 1px solid {BORDER};
    border-radius: 10px;
    background: transparent;
}}
#StatusCard:hover {{ background: {BG_CARD}; }}
#StatusTitle {{ font-size: 13px; font-weight: 500; background: transparent; }}
#StatusDetail {{ font-size: 12px; color: {TEXT_3}; font-family: {MONO_CSS}; background: transparent; }}

/* разделы */
#PageHeader {{ border-bottom: 1px solid {DIVIDER}; }}
#PageTitle {{ font-size: 20px; font-weight: 600; }}
#PlaceholderTitle {{ font-size: 15px; font-weight: 600; }}
#PlaceholderText {{ font-size: 13px; color: {TEXT_2}; }}
#PlaceholderStage {{
    font-size: 12px; color: {TEXT_3};
    font-family: {MONO_CSS};
    border: 1px solid {BORDER}; border-radius: 6px;
    padding: 2px 8px;
}}

/* меню (в т.ч. меню иконки в трее) */
QMenu {{
    background: {BG_CARD};
    border: 1px solid {BORDER};
    border-radius: 12px;
    padding: 6px;
}}
QMenu::item {{
    padding: 8px 20px 8px 14px;
    border-radius: 8px;
    color: {TEXT};
    background: transparent;
}}
QMenu::item:selected {{ background: {BG_SELECTED}; }}
QMenu::item:disabled {{ color: {TEXT_3}; }}
QMenu::separator {{ height: 1px; background: {DIVIDER}; margin: 6px 8px; }}
#TrayHeader {{ background: transparent; }}
#TrayHeaderTitle {{ font-size: 14px; font-weight: 600; background: transparent; }}
#TrayHeaderStatus {{ font-size: 12px; color: {TEXT_2}; background: transparent; }}

QToolTip {{
    background: {BG_CARD}; color: {TEXT};
    border: 1px solid {BORDER}; padding: 4px 8px;
}}
"""
