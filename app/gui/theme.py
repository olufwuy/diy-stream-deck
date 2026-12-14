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

DRAG_SHADOW = "#B3000000"   # тень поднятой карточки (ARGB)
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


CHEVRON = (Path(__file__).with_name("assets") / "chevron.svg").as_posix()   # стрелка выпадающих списков
CHECK = (Path(__file__).with_name("assets") / "check.svg").as_posix()       # галочка в чекбоксе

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

/* sidebar */
#Sidebar {{
    background: {BG_SIDEBAR};
    border-right: 1px solid {DIVIDER};
}}
#NavButton {{
    text-align: left;
    min-height: 40px; max-height: 40px;
    padding: 0 11px;   /* иконка на одном месте в свёрнутом (40 px) и развёрнутом меню */
    border: 0; border-radius: 8px;
    background: transparent;
    color: {TEXT_2};
}}
#NavButton:hover {{ background: {BG_CARD}; color: {TEXT}; }}
#NavButton:checked {{ background: {BG_SELECTED}; color: {TEXT}; font-weight: 500; }}
#NavButton:focus {{ outline: none; }}
#SidebarToggle {{
    border: 1px solid transparent; border-radius: 8px;
    background: transparent;
}}
#SidebarToggle:hover {{ border-color: {DIVIDER}; }}
#SidebarToggle:focus {{ outline: none; }}

#StatusCard {{
    min-height: 52px; max-height: 52px;
    padding: 0;
    border: 0; border-radius: 8px;
    background: transparent;
}}
#StatusCard:hover {{ background: {BG_CARD}; }}
#StatusCard:checked {{ background: {BG_SELECTED}; }}
#StatusCard:focus {{ outline: none; }}
#StatusTitle {{ font-size: 14px; color: {TEXT_2}; background: transparent; }}
#StatusDetail {{ font-size: 11px; color: {TEXT_3}; font-family: {MONO_CSS}; background: transparent; }}

/* sections */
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

/* Buttons section */
#Tabs {{
    background: {BG_SIDEBAR};
    border: 1px solid {DIVIDER}; border-radius: 10px;
}}
#Tab {{
    min-height: 30px; max-height: 30px;
    padding: 0 12px;
    border: 0; border-radius: 7px;
    background: transparent;
    color: {TEXT_2}; font-size: 13px;
}}
#Tab[active="true"] {{ background: #1F2328; color: {TEXT}; font-weight: 500; }}
#Tab:disabled {{ color: {TEXT_2}; }}
#HeaderStatus {{ font-size: 13px; color: {TEXT_2}; }}
#SectionCaption {{ font-size: 13px; color: {TEXT_3}; }}
#Hint {{ font-size: 13px; color: {TEXT_3}; }}

/* right panel (inspector) */
#Inspector {{ background: {BG_PANEL}; }}
#InspectorScroll {{
    background: {BG_PANEL};
    border: 0; border-left: 1px solid {DIVIDER};
}}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #3A3F47; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #4A505A; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
#Caption {{ font-size: 12px; color: {TEXT_3}; }}
#InspectorTitle {{ font-size: 18px; font-weight: 600; }}
#FieldLabel {{ font-size: 12px; color: {TEXT_2}; }}
#Note {{ font-size: 12px; color: {TEXT_3}; }}
QLineEdit {{
    min-height: 36px;
    padding: 0 12px;
    border: 1px solid {BORDER_FIELD}; border-radius: 8px;
    background: {BG_FIELD};
    color: {TEXT};
    selection-background-color: {ACCENT}; selection-color: {ON_ACCENT};
}}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QLineEdit:read-only, QLineEdit:disabled {{ color: {TEXT_3}; }}
QLineEdit[invalid="true"] {{ border-color: {ERROR}; }}
#MonoEdit {{ font-family: {MONO_CSS}; font-size: 13px; }}
#TextMacroEdit {{
    padding: 8px 10px;
    border: 1px solid {BORDER_FIELD}; border-radius: 8px;
    background: {BG_FIELD};
    color: {TEXT};
    selection-background-color: {ACCENT}; selection-color: {ON_ACCENT};
}}
#TextMacroEdit[mono="true"] {{ font-family: {MONO_CSS}; font-size: 13px; }}
#TextMacroEdit:focus {{ border-color: {ACCENT}; }}
#TextMacroEdit:disabled {{ color: {TEXT_3}; }}
#FieldError {{ font-size: 12px; color: {ERROR}; }}
#Banner {{
    font-size: 12px; color: {WARN};
    background: rgba(245, 184, 75, 0.08);
    border: 1px solid rgba(245, 184, 75, 0.35); border-radius: 8px;
    padding: 8px 10px;
}}
QComboBox {{
    min-height: 36px;
    padding: 0 12px;
    border: 1px solid {BORDER_FIELD}; border-radius: 8px;
    background: {BG_FIELD};
    color: {TEXT};
}}
QComboBox:focus, QComboBox:on {{ border-color: {ACCENT}; }}
QComboBox:disabled {{ color: {TEXT_3}; }}
QComboBox[invalid="true"] {{ border-color: {ERROR}; }}
QComboBox::drop-down {{ border: 0; width: 30px; }}
QComboBox::down-arrow {{ image: url("{CHEVRON}"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{
    background: {BG_CARD};
    border: 1px solid {BORDER}; border-radius: 8px;
    padding: 4px; outline: 0;
    color: {TEXT};
    selection-background-color: {BG_SELECTED}; selection-color: {TEXT};
}}
QComboBox QAbstractItemView::item {{ min-height: 32px; padding: 0 8px; border-radius: 6px; }}
#IconButton {{
    min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px;
    border: 1px solid {BORDER_FIELD}; border-radius: 8px;
    background: transparent;
}}
#IconButton:hover {{ background: {BG_SELECTED}; }}
#LinkButton {{
    border: 0; background: transparent;
    color: {ACCENT}; font-size: 12px;
    padding: 4px 6px;
}}
#LinkButton:hover {{ color: {ACCENT_HOVER}; }}
#LinkButton:disabled {{ color: {TEXT_3}; }}
#ActionCard {{
    border: 1px solid {BORDER_FIELD}; border-radius: 10px;
    background: {BG_FIELD};
}}
#Chip {{
    font-size: 11px; color: {TEXT_2};
    background: {BG_SEGMENT}; border-radius: 6px;
    padding: 3px 8px;
}}
#ActionTitle {{ background: transparent; }}
#Keycap {{
    font-family: {MONO_CSS}; font-size: 12px; font-weight: 500;
    padding: 5px 9px;
    background: #22262C;
    border: 1px solid #33383F; border-bottom-width: 2px; border-radius: 6px;
}}
#Segmented {{
    background: #0E0F11;
    border: 1px solid {DIVIDER}; border-radius: 10px;
}}
#Segment {{
    min-height: 32px; max-height: 32px;
    border: 0; border-radius: 7px;
    background: transparent;
    color: #5F656E; font-size: 13px; font-weight: 500;
}}
#Segment:checked {{ background: {BG_SEGMENT}; color: {TEXT}; }}
#SecondaryButton {{
    min-height: 40px; max-height: 40px;
    padding: 0 18px;
    border: 1px solid {BORDER_FIELD}; border-radius: 10px;
    background: {BG_FIELD};
    color: {TEXT}; font-size: 13px; font-weight: 500;
}}
#SecondaryButton:hover {{ background: {BG_SELECTED}; }}
#SecondaryButton:disabled {{ color: {TEXT_3}; }}

#RecordButton {{
    min-height: 32px; max-height: 32px;
    padding: 0 12px;
    border: 1px solid {BORDER_FIELD}; border-radius: 8px;
    background: transparent;
    color: {TEXT}; font-size: 13px;
}}
#RecordButton:hover {{ background: {BG_SELECTED}; }}
#RecordButton[recording="true"] {{
    border-color: {ERROR}; color: {ERROR};
    background: rgba(255, 107, 107, 0.08);
    font-family: {MONO_CSS};
}}

/* action picker window */
#PickerCard {{
    background: #15171A;
    border: 1px solid #2A2E34; border-radius: 16px;
}}
#PickerSection {{ border-bottom: 1px solid {BORDER}; background: transparent; }}
#PickerFooter {{ border-top: 1px solid {BORDER}; background: transparent; }}
#PickerTitle {{ font-size: 16px; font-weight: 600; background: transparent; }}
#PickerClose {{
    min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px;
    border: 0; border-radius: 8px; background: transparent;
}}
#PickerClose:hover {{ background: {BG_SELECTED}; }}
#PickerSearch {{
    min-height: 38px;
    background: #0E0F11;
    border: 1px solid #262A2F; border-radius: 10px;
    padding: 0 8px;
}}
#PickerSearch:focus {{ border-color: {ACCENT}; }}
#PickerCats {{ border-right: 1px solid {BORDER}; background: transparent; }}
#PickerCat {{
    min-height: 38px; max-height: 38px;
    border: 0; border-radius: 8px;
    background: transparent;
}}
#PickerCat:hover {{ background: {BG_CARD}; }}
#PickerCat:checked {{ background: #22262C; }}
#PickerCatName {{ font-size: 14px; color: {TEXT_2}; background: transparent; }}
#PickerCatName[active="true"] {{ color: {TEXT}; }}
#PickerCatCount {{ font-size: 12px; color: {TEXT_3}; background: transparent; }}
#PickerScroll, #PickerPanel {{ background: #15171A; border: 0; }}
#PickerHint {{ font-size: 12px; color: {TEXT_3}; padding: 0 4px 4px 4px; background: transparent; }}
#PickerAction {{
    border: 1px solid #262A2F; border-radius: 10px;
    background: {BG_FIELD};
}}
#PickerAction:hover {{ border-color: #3A3F47; }}
#PickerAction[selected="true"] {{ border-color: {ACCENT}; background: #1C2130; }}
#PickerAction[disabled="true"] {{ background: transparent; border-color: {DIVIDER}; }}
#PickerActionName {{ font-size: 14px; font-weight: 500; background: transparent; }}
#PickerActionDesc {{ font-size: 12px; color: {TEXT_2}; background: transparent; }}
#PickerAction[disabled="true"] #PickerActionName, #PickerAction[disabled="true"] #PickerActionDesc {{ color: {TEXT_3}; }}
#PickerSoon {{
    font-size: 11px; color: {TEXT_3};
    border: 1px solid {BORDER_FIELD}; border-radius: 4px;
    padding: 1px 6px; background: transparent;
}}
#KeyBadge {{
    font-family: {MONO_CSS}; font-size: 10px; font-weight: 500;
    color: {TEXT_2};
    border: 1px solid #33383F; border-radius: 4px;
    padding: 1px 5px; background: transparent;
}}
#DialogButton {{
    min-height: 38px; max-height: 38px;
    padding: 0 16px;
    border: 1px solid {BORDER_FIELD}; border-radius: 10px;
    background: transparent;
    color: {TEXT}; font-size: 13px;
}}
#DialogButton:hover {{ background: {BG_SELECTED}; }}
#SmallButton {{
    min-height: 26px; max-height: 26px;
    padding: 0 12px;
    border: 1px solid {BORDER_FIELD}; border-radius: 8px;
    background: transparent;
    color: {TEXT}; font-size: 12px;
}}
#SmallButton:hover:enabled {{ background: {BG_SELECTED}; }}
#SmallButton:disabled {{ color: {TEXT_3}; border-color: {BORDER}; }}
#PrimaryButton {{
    min-height: 38px; max-height: 38px;
    padding: 0 18px;
    border: 0; border-radius: 10px;
    background: {ACCENT};
    color: {ON_ACCENT}; font-size: 13px; font-weight: 600;
}}
#PrimaryButton:hover {{ background: {ACCENT_HOVER}; }}
#PrimaryButton:disabled {{ background: {BORDER_FIELD}; color: {TEXT_3}; }}

/* tabs: plus */
#TabPlus {{
    min-width: 30px; max-width: 30px; min-height: 30px; max-height: 30px;
    border: 0; border-radius: 7px; background: transparent;
}}
#TabPlus:hover, #Tab:hover {{ background: {BG_CARD}; }}
#Tab[active="true"]:hover {{ background: #1F2328; }}

/* Presets section */
#PresetsScroll, #PresetsList {{ background: {BG}; border: 0; }}
#PresetCard {{
    background: {BG_CARD};
    border: 1px solid {BORDER}; border-radius: 14px;
}}
#PresetCard[active="true"] {{ border-color: #3A4670; }}
#PresetName {{ font-size: 15px; font-weight: 600; background: transparent; }}
#ActiveChip {{
    font-size: 11px; color: {ACCENT_HOVER};
    background: #1C2130; border-radius: 6px;
    padding: 3px 8px;
}}
#MoreButton {{
    min-width: 30px; max-width: 30px; min-height: 30px; max-height: 30px;
    border: 0; border-radius: 7px; background: transparent;
}}
#MoreButton:hover {{ background: {BG_SELECTED}; }}
#CardButton {{
    min-height: 34px; max-height: 34px;
    border: 1px solid {BORDER_FIELD}; border-radius: 8px;
    background: transparent;
    color: {TEXT}; font-size: 13px;
}}
#CardButton:hover {{ background: {BG_SELECTED}; }}
#ActivateButton {{
    min-height: 34px; max-height: 34px;
    border: 0; border-radius: 8px;
    background: #23272D;
    color: {TEXT}; font-size: 13px; font-weight: 500;
}}
#ActivateButton:hover {{ background: #2A2F36; }}
#ActivateButton[active="true"] {{ background: #1C2130; color: {ACCENT_HOVER}; }}
#NewPresetCard {{
    border: 1px dashed #33383F; border-radius: 14px;
    background: transparent;
}}
#NewPresetCard:hover {{ border-color: {ACCENT}; background: {BG_CARD}; }}
#NewPresetTitle {{ font-size: 14px; color: {TEXT_2}; background: transparent; }}
#PanelTitle {{ font-size: 16px; font-weight: 600; }}
#WayCard {{
    border: 1px solid {BORDER}; border-radius: 12px;
    background: {BG_CARD};
}}
#WayName {{ font-size: 14px; font-weight: 500; background: transparent; }}
#WayDesc {{ font-size: 12px; color: {TEXT_2}; background: transparent; }}

/* preset window: empty / copy */
#SegmentLive {{
    min-height: 32px; max-height: 32px;
    border: 0; border-radius: 7px;
    background: transparent;
    color: {TEXT_2}; font-size: 13px; font-weight: 500;
    padding: 0 10px;
}}
#SegmentLive:checked {{ background: {BG_SEGMENT}; color: {TEXT}; }}

/* Device section */
#DeviceCard {{
    background: {BG_CARD};
    border: 1px solid {BORDER}; border-radius: 14px;
}}
#CardTitle {{ font-size: 15px; font-weight: 600; background: transparent; }}
#CardAside {{ font-size: 12px; color: {TEXT_2}; background: transparent; }}
#InfoRow {{ border-bottom: 1px solid {DIVIDER}; background: transparent; }}
#InfoName {{ font-size: 13px; color: {TEXT_2}; background: transparent; }}
#InfoValue {{ font-size: 13px; background: transparent; }}
#InfoValueMono {{ font-size: 12px; font-family: {MONO_CSS}; background: transparent; }}
#InfoValueMuted {{ font-size: 13px; color: {TEXT_3}; background: transparent; }}
#EventLog {{
    background: {BG_SIDEBAR};
    border: 0; border-radius: 9px;
    padding: 8px 10px;
    font-family: {MONO_CSS}; font-size: 12px; color: {TEXT_2};
}}
QCheckBox {{ font-size: 13px; spacing: 10px; background: transparent; }}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border: 1px solid {BORDER_FIELD}; border-radius: 4px;
    background: {BG_FIELD};
}}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url("{CHECK}"); }}

/* Settings section */
#SectionTitle {{ font-size: 13px; font-weight: 600; color: {TEXT_2}; margin-bottom: 4px; background: transparent; }}
#SettingRow {{ border-bottom: 1px solid {DIVIDER}; background: transparent; }}
#SettingName {{ font-size: 14px; background: transparent; }}
#SettingDesc {{ font-size: 12px; color: {TEXT_3}; background: transparent; }}
#SettingDesc[error="true"] {{ color: {WARN}; }}
#PortCombo {{ font-family: {MONO_CSS}; font-size: 12px; min-height: 30px; }}
#SettingPath {{ font-size: 12px; color: {TEXT_3}; font-family: {MONO_CSS}; background: transparent; }}

/* Macros section */
#MacroList {{ background: {BG_PANEL}; }}
#MacroListScroll {{ background: {BG_PANEL}; border: 0; border-right: 1px solid {DIVIDER}; }}
#MacroItem {{
    border: 0; border-radius: 8px;
    background: transparent;
    text-align: left;
}}
#MacroItem:hover {{ background: {BG_CARD}; }}
#MacroItem:checked {{ background: {BG_SELECTED}; }}
#MacroItemTitle {{ font-size: 14px; background: transparent; }}
#MacroItemSub {{ font-size: 12px; color: {TEXT_3}; background: transparent; }}
#StepRow {{
    background: {BG_CARD};
    border: 1px solid {BORDER}; border-radius: 10px;
}}
#StepNumber {{
    font-family: {MONO_CSS}; font-size: 12px; color: {TEXT_3};
    min-width: 18px; background: transparent;
}}
#StepTool {{
    min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px;
    border: 0; border-radius: 6px; background: transparent;
}}
#StepTool:hover {{ background: {BG_SELECTED}; }}
#StepTool:disabled {{ background: transparent; }}
#StepRow[dragging="true"] {{ background: {BG_SELECTED}; border: 1px solid {ACCENT}; }}
#StepGrip {{ background: transparent; }}
#StepPlaceholder {{ background: transparent; border: 1px dashed {ACCENT}; border-radius: 10px; }}
QSpinBox {{
    min-height: 34px; min-width: 120px;
    padding: 0 10px;
    border: 1px solid {BORDER_FIELD}; border-radius: 8px;
    background: {BG_FIELD};
    color: {TEXT};
    font-family: {MONO_CSS}; font-size: 13px;
}}
QSpinBox:focus {{ border-color: {ACCENT}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: 0; }}
#DangerLink {{
    border: 0; background: transparent;
    color: #FF9B9B; font-size: 12px;
    padding: 4px 6px;
}}
#DangerLink:hover {{ color: {ERROR}; }}

/* confirmation windows */
QMessageBox {{ background: {BG_CARD}; }}
QMessageBox QLabel {{ color: {TEXT}; }}
QMessageBox QPushButton {{
    min-height: 34px; min-width: 96px;
    padding: 0 14px;
    border: 1px solid {BORDER_FIELD}; border-radius: 8px;
    background: {BG_FIELD};
    color: {TEXT}; font-size: 13px;
}}
QMessageBox QPushButton:hover {{ background: {BG_SELECTED}; }}
QMessageBox QPushButton:default {{ border-color: {ACCENT}; }}

/* menus (including the tray menu) */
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
