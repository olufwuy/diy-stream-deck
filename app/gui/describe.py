"""Как показывать кнопку из config.json: подпись, иконка, категория, название действия, клавиши.

Работает с «сырым» JSON (ConfigStore.raw()), потому что там есть поля, которые ядро не читает
(icon, color, mode). Сам JSON уже проверен parse_config, так что обязательные поля на месте.
"""

import re
from dataclasses import dataclass, field
from typing import Optional

import audio
import obs
import presets
from gui.icons import TILE_ICONS

ICON_TITLES = {
    "mic_off": "Микрофон выкл.", "headphones": "Наушники", "broadcast": "Эфир", "record": "Запись",
    "gamepad": "Игра", "coffee": "Отошёл", "play_pause": "Пауза / плей", "next": "Следующий",
    "prev": "Предыдущий", "volume": "Громкость", "volume_off": "Звук выкл.", "keyboard": "Клавиатура",
    "refresh": "Обновить", "layers": "Пресеты", "text": "Текст", "macro": "Макрос",
    "launch": "Запуск программы", "link": "Ссылка",
}

MEDIA_COMMAND_TITLES = {
    "play_pause": "Пауза / воспроизведение",
    "play": "Воспроизведение",
    "pause": "Пауза",
    "next": "Следующий трек",
    "prev": "Предыдущий трек",
}

AUDIO_COMMAND_TITLES = {
    "mic_mute": "Мьют микрофона",
    "app_mute": "Мьют приложения",
    "volume_up": "Громкость +",
    "volume_down": "Громкость −",
}
_AUDIO_ICONS = {"mic_mute": "mic_off", "app_mute": "volume_off", "volume_up": "volume", "volume_down": "volume"}

OBS_COMMAND_TITLES = {
    "stream": "Старт / стоп стрима",
    "record": "Старт / стоп записи",
    "scene": "Переключить сцену",
    "source_mute": "Мьют источника",
}
_OBS_ICONS = {"stream": "broadcast", "record": "record", "scene": "layers", "source_mute": "mic_off"}

# Системные медиаклавиши из keys.py — у них своя иконка и категория.
_MEDIA_KEY_ICONS = {
    "volume_mute": "volume_off", "mute": "volume_off",
    "volume_up": "volume", "volume_down": "volume",
    "play_pause": "play_pause", "stop_media": "play_pause",
    "next_track": "next", "prev_track": "prev", "previous_track": "prev",
}

_KEY_TITLES = {
    "ctrl": "Ctrl", "control": "Ctrl", "lctrl": "Ctrl", "rctrl": "RCtrl",
    "shift": "Shift", "lshift": "Shift", "rshift": "RShift",
    "alt": "Alt", "lalt": "Alt", "ralt": "RAlt", "altgr": "AltGr",
    "win": "Win", "lwin": "Win", "rwin": "RWin", "windows": "Win", "menu": "Menu", "apps": "Menu",
    "enter": "Enter", "return": "Enter", "esc": "Esc", "escape": "Esc", "tab": "Tab", "space": "Space",
    "backspace": "Backspace", "delete": "Del", "del": "Del", "insert": "Ins", "ins": "Ins",
    "home": "Home", "end": "End", "pageup": "PgUp", "page_up": "PgUp", "pgup": "PgUp",
    "pagedown": "PgDn", "page_down": "PgDn", "pgdn": "PgDn",
    "left": "←", "up": "↑", "right": "→", "down": "↓",
    "capslock": "Caps", "caps_lock": "Caps", "printscreen": "PrtSc", "print_screen": "PrtSc", "prtsc": "PrtSc",
    "pause": "Pause", "numlock": "NumLock", "num_lock": "NumLock", "scrolllock": "ScrLk", "scroll_lock": "ScrLk",
    "volume_mute": "Mute", "mute": "Mute", "volume_up": "Vol +", "volume_down": "Vol −",
    "play_pause": "Play/Pause", "stop_media": "Stop", "next_track": "Next", "prev_track": "Prev",
    "previous_track": "Prev",
    "minus": "-", "equals": "=", "plus": "=", "comma": ",", "period": ".", "dot": ".", "slash": "/",
    "backtick": "`", "grave": "`", "lbracket": "[", "backslash": "\\", "rbracket": "]",
    "semicolon": ";", "quote": "'",
}


def _norm(part: str) -> str:
    part = part.strip().lower()
    return part.replace(" ", "_").replace("-", "_") if len(part) > 1 else part


def key_title(part: str) -> str:
    """"ctrl" -> "Ctrl", "f13" -> "F13", "a" -> "A", "num5" -> "Num 5"."""
    name = _norm(part)
    if name in _KEY_TITLES:
        return _KEY_TITLES[name]
    if len(name) == 1:
        return name.upper()
    if name[0] == "f" and name[1:].isdigit():
        return name.upper()
    if name.startswith("num") and name[3:].isdigit():
        return f"Num {name[3:]}"
    return name.replace("_", " ").title()


@dataclass
class ButtonView:
    number: int
    assigned: bool
    label: str = ""                     # подпись как в конфиге (может быть пустой)
    icon: str = "empty"                 # ключ из TILE_ICONS
    color: Optional[str] = None         # цвет подсветки "#RRGGBB" или None
    mode: str = "event"                 # "event" — выполняет программа, "key" — устройство
    category: str = ""                  # «Клавиатура», «Медиа»
    action: str = "Не назначена"        # «Комбинация клавиш», «Пауза / воспроизведение»
    keycaps: list[str] = field(default_factory=list)
    params: list[tuple[str, str]] = field(default_factory=list)
    # сырые значения для редактора
    kind: str = ""                      # "key" | "media" | "" (не назначена)
    keys: str = ""
    app: str = ""
    command: str = ""
    icon_set: str = ""                  # иконка, явно заданная в конфиге ("" — подбирается сама)
    preset_target: str = ""             # для "preset": "next" / "prev" / id пресета
    text: str = ""                      # для "text"
    macro: str = ""                     # для "macro": id макроса
    step: int = 0                       # для "audio": шаг громкости, %
    path: str = ""                      # для "launch": программа или файл
    args: str = ""                      # для "launch": аргументы
    target: str = ""                    # для "open": ссылка, папка или файл

    @property
    def title(self) -> str:
        """Что писать на плитке и в заголовке инспектора."""
        return self.label.strip() or (self.action if self.assigned else "Пусто")


def describe(number: int, raw: Optional[dict], data: Optional[dict] = None) -> ButtonView:
    """data — весь конфиг: нужен, чтобы показать имя пресета у «Переключить на пресет»."""
    if not isinstance(raw, dict) or "action" not in raw:
        return ButtonView(number, assigned=False)

    view = ButtonView(number, assigned=True, label=str(raw.get("label", "")))
    color = raw.get("color")
    if isinstance(color, str) and len(color) == 7 and color.startswith("#"):
        view.color = color.upper()
    if raw.get("mode") == "key":
        view.mode = "key"

    kind = raw.get("action")
    view.kind = kind if kind in ("key", "media", "preset", "text", "macro", "audio", "obs", "launch", "open") else ""
    if kind == "key":
        text = str(raw.get("keys", ""))
        view.keys = text
        parts = [p for p in text.split("+") if p.strip()]
        view.category = "Клавиатура"
        view.keycaps = [key_title(p) for p in parts]
        view.params = [("Клавиши", text)]
        media_icon = _MEDIA_KEY_ICONS.get(_norm(parts[0])) if len(parts) == 1 else None
        if media_icon:
            view.action, view.icon = "Медиаклавиша", media_icon
        else:
            view.action = "Комбинация клавиш" if len(parts) > 1 else "Клавиша"
            view.icon = "keyboard"
    elif kind == "media":
        command = str(raw.get("command", ""))
        view.app, view.command = str(raw.get("app", "")), command
        view.category = "Медиа"
        view.action = MEDIA_COMMAND_TITLES.get(command, command)
        view.icon = {"next": "next", "prev": "prev"}.get(command, "play_pause")
        view.params = [("Приложение", str(raw.get("app", ""))), ("Команда", view.action)]
    elif kind == "audio":
        command = str(raw.get("command", ""))
        view.command = command
        view.category = "Звук"
        view.action = AUDIO_COMMAND_TITLES.get(command, command)
        view.icon = _AUDIO_ICONS.get(command, "volume")
        if command != "mic_mute":
            view.app = str(raw.get("app", ""))
            view.params = [("Приложение", view.app)]
        if command.startswith("volume_"):
            view.step = raw.get("step", audio.DEFAULT_STEP)
            view.params.append(("Шаг", f"{view.step}%"))
    elif kind == "obs":
        command = str(raw.get("command", ""))
        view.command = command
        view.category = "OBS"
        view.action = OBS_COMMAND_TITLES.get(command, command)
        view.icon = _OBS_ICONS.get(command, "broadcast")
        if command in obs.TARGET_COMMANDS:
            view.app = str(raw.get("target", ""))     # то же поле панели, что и «Приложение»
            view.params = [("Сцена" if command == "scene" else "Источник", view.app)]
    elif kind == "text":
        view.text = str(raw.get("text", ""))
        view.category, view.action, view.icon = "Клавиатура", "Текстовый макрос", "text"
        first = view.text.strip().splitlines()[0] if view.text.strip() else ""
        view.params = [("Текст", first[:40] + ("…" if len(first) > 40 or "\n" in view.text.strip() else ""))]
    elif kind == "macro":
        view.macro = str(raw.get("macro", ""))
        title = macro_title(data, view.macro) if data else view.macro
        view.category, view.action, view.icon = "Макросы", f"Макрос «{title}»", "macro"
    elif kind == "launch":
        view.path, view.args = str(raw.get("path", "")), str(raw.get("args", ""))
        view.category, view.icon = "Система", "launch"
        name = _file_name(view.path)
        view.action = f"Запуск: {name}" if name else "Запустить программу"
        view.params = [("Программа", view.path)] + ([("Аргументы", view.args)] if view.args.strip() else [])
    elif kind == "open":
        view.target = str(raw.get("target", ""))
        view.category, view.icon = "Система", "link"
        short = _short_target(view.target)
        view.action = f"Открыть: {short}" if short else "Открыть ссылку или папку"
        view.params = [("Адрес", view.target)]
    elif kind == "preset":
        target = str(raw.get("preset", ""))
        view.preset_target = target
        view.category = "Система"
        if target in ("next", "prev"):
            view.action = "Следующий пресет" if target == "next" else "Предыдущий пресет"
            view.icon = "refresh"
        else:
            name = presets.title(data, target) if data else target
            view.action = f"Пресет «{name}»"
            view.icon = "layers"
    else:
        view.category, view.action = "?", f"Неизвестное действие {kind!r}"

    icon = raw.get("icon")
    if isinstance(icon, str) and icon in TILE_ICONS:
        view.icon = view.icon_set = icon
    return view


def _file_name(path: str) -> str:
    """Имя файла или папки из пути: obs64.exe из C:/OBS/obs64.exe."""
    return path.strip().strip('"').replace("/", "\\").rstrip("\\").rsplit("\\", 1)[-1]


def _short_target(target: str) -> str:
    """Ссылка -> домен без www ("https://www.youtube.com/watch" -> "youtube.com"), папка или файл -> имя."""
    text = target.strip().strip('"')
    match = re.match(r"^[a-z][a-z0-9+.-]*://([^/?#]*)", text, re.I)
    if match:
        host = match.group(1).rsplit("@", 1)[-1]
        return host[4:] if host.lower().startswith("www.") else host
    if re.match(r"^[a-z][a-z0-9+.-]+:", text, re.I):      # mailto:, steam: — как есть
        return text
    return _file_name(text)


def macro_title(data: Optional[dict], macro_id: str) -> str:
    macro = (data or {}).get("macros", {}).get(macro_id)
    title = macro.get("title") if isinstance(macro, dict) else None
    return title.strip() if isinstance(title, str) and title.strip() else macro_id


def preset_title(data: dict, preset_id: str) -> str:
    """Имя пресета для показа: preset_meta[id].title или сам id."""
    return presets.title(data, preset_id)


def preset_color(data: dict, preset_id: str) -> Optional[str]:
    return presets.color(data, preset_id)
