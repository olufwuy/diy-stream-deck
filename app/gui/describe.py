"""Как показывать кнопку из config.json: подпись, иконка, категория, название действия, клавиши.

Работает с «сырым» JSON (ConfigStore.raw()), потому что там есть поля, которые ядро не читает
(icon, color, mode). Сам JSON уже проверен parse_config, так что обязательные поля на месте.
"""

import re
from dataclasses import dataclass, field
from typing import Optional

import audio
from config import HTTP_METHODS
from hidmap import can_run_on_device
import obs
import presets
from gui.icons import TILE_ICONS
from i18n import tr


def icon_titles() -> dict[str, str]:
    return {
        "mic_off": tr("Mic off"), "headphones": tr("Headphones"), "broadcast": tr("Broadcast"),
        "record": tr("Recording"), "gamepad": tr("Game"), "coffee": tr("Away"), "play_pause": tr("Play / pause"),
        "next": tr("Next"), "prev": tr("Previous"), "volume": tr("Volume"), "volume_off": tr("Sound off"),
        "keyboard": tr("Keyboard"), "refresh": tr("Refresh"), "layers": tr("Presets"), "text": tr("Text"),
        "macro": tr("Macro"), "launch": tr("Launch program"), "link": tr("Link"),
    }


def media_command_titles() -> dict[str, str]:
    return {
        "play_pause": tr("Play / pause"),
        "play": tr("Play"),
        "pause": tr("Pause"),
        "next": tr("Next track"),
        "prev": tr("Previous track"),
    }


def audio_command_titles() -> dict[str, str]:
    return {
        "mic_mute": tr("Mute microphone"),
        "app_mute": tr("Mute app"),
        "volume_up": tr("Volume +"),
        "volume_down": tr("Volume −"),
    }

_AUDIO_ICONS = {"mic_mute": "mic_off", "app_mute": "volume_off", "volume_up": "volume", "volume_down": "volume"}


def obs_command_titles() -> dict[str, str]:
    return {
        "stream": tr("Start / stop stream"),
        "record": tr("Start / stop recording"),
        "scene": tr("Switch scene"),
        "source_mute": tr("Mute source"),
        "source_visible": tr("Show/hide source"),
    }


_OBS_ICONS = {"stream": "broadcast", "record": "record", "scene": "layers", "source_mute": "mic_off", "source_visible": "record"}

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
    device_ok: bool = False             # действие подходит для режима key (выполняет плата)
    mode: str = "event"                 # "event" — выполняет программа, "key" — устройство
    category: str = ""                  # «Keyboard», «Media»
    action: str = ""                    # «Key combination», «Play / pause»; пусто — не назначена
    is_media_key: bool = False          # kind "key" с одной системной медиаклавишей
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
    url: str = ""                       # для "http"
    method: str = ""                    # для "http": как в конфиге ("" — выбирается сама)
    body: str = ""                      # для "http"

    @property
    def title(self) -> str:
        """Что писать на плитке и в заголовке инспектора."""
        return self.label.strip() or (self.action if self.assigned else tr("Empty slot"))


def describe(number: int, raw: Optional[dict], data: Optional[dict] = None) -> ButtonView:
    """data — весь конфиг: нужен, чтобы показать имя пресета у «Переключить на пресет»."""
    if not isinstance(raw, dict) or "action" not in raw:
        return ButtonView(number, assigned=False)

    view = ButtonView(number, assigned=True, label=str(raw.get("label", "")))
    color = raw.get("color")
    if isinstance(color, str) and len(color) == 7 and color.startswith("#"):
        view.color = color.upper()
    view.device_ok = can_run_on_device(raw)
    if raw.get("mode") == "key" and view.device_ok:
        view.mode = "key"

    kind = raw.get("action")
    view.kind = kind if kind in ("key", "media", "preset", "text", "macro", "audio", "obs", "launch", "open", "http") else ""
    if kind == "key":
        text = str(raw.get("keys", ""))
        view.keys = text
        parts = [p for p in text.split("+") if p.strip()]
        view.category = tr("Keyboard")
        view.keycaps = [key_title(p) for p in parts]
        view.params = [(tr("Keys"), text)]
        media_icon = _MEDIA_KEY_ICONS.get(_norm(parts[0])) if len(parts) == 1 else None
        if media_icon:
            view.action, view.icon = tr("Media key"), media_icon
            view.is_media_key = True
        else:
            view.action = tr("Key combination") if len(parts) > 1 else tr("Key")
            view.icon = "keyboard"
    elif kind == "media":
        command = str(raw.get("command", ""))
        view.app, view.command = str(raw.get("app", "")), command
        view.category = tr("Media")
        view.action = media_command_titles().get(command, command)
        view.icon = {"next": "next", "prev": "prev"}.get(command, "play_pause")
        view.params = [(tr("App"), str(raw.get("app", ""))), (tr("Command"), view.action)]
    elif kind == "audio":
        command = str(raw.get("command", ""))
        view.command = command
        view.category = tr("Sound")
        view.action = audio_command_titles().get(command, command)
        view.icon = _AUDIO_ICONS.get(command, "volume")
        if command != "mic_mute":
            view.app = str(raw.get("app", ""))
            view.params = [(tr("App"), view.app)]
        if command.startswith("volume_"):
            view.step = raw.get("step", audio.DEFAULT_STEP)
            view.params.append((tr("Step"), f"{view.step}%"))
    elif kind == "obs":
        command = str(raw.get("command", ""))
        view.command = command
        view.category = "OBS"
        view.action = obs_command_titles().get(command, command)
        view.icon = _OBS_ICONS.get(command, "broadcast")
        if command in obs.TARGET_COMMANDS:
            view.app = str(raw.get("target", ""))     # то же поле панели, что и «Приложение»
            view.params = [(tr("Scene") if command == "scene" else tr("Source"), view.app)]
    elif kind == "text":
        view.text = str(raw.get("text", ""))
        view.category, view.action, view.icon = tr("Keyboard"), tr("Text macro"), "text"
        first = view.text.strip().splitlines()[0] if view.text.strip() else ""
        view.params = [(tr("Text"), first[:40] + ("…" if len(first) > 40 or "\n" in view.text.strip() else ""))]
    elif kind == "macro":
        view.macro = str(raw.get("macro", ""))
        title = macro_title(data, view.macro) if data else view.macro
        view.category, view.action, view.icon = tr("Macros"), tr("Macro \"{title}\"", title=title), "macro"
    elif kind == "launch":
        view.path, view.args = str(raw.get("path", "")), str(raw.get("args", ""))
        view.category, view.icon = tr("System"), "launch"
        name = _file_name(view.path)
        view.action = tr("Launch: {name}", name=name) if name else tr("Launch program")
        view.params = [(tr("Program"), view.path)] + ([(tr("Arguments"), view.args)] if view.args.strip() else [])
    elif kind == "open":
        view.target = str(raw.get("target", ""))
        view.category, view.icon = tr("System"), "link"
        short = _short_target(view.target)
        view.action = tr("Open: {target}", target=short) if short else tr("Open link or folder")
        view.params = [(tr("Address"), view.target)]
    elif kind == "http":
        view.url, view.body = str(raw.get("url", "")), str(raw.get("body", ""))
        method = str(raw.get("method", "")).strip().upper()
        view.method = method if method in HTTP_METHODS else ""
        view.category, view.icon = tr("Services"), "link"
        shown = view.method or ("POST" if view.body.strip() else "GET")
        host = _short_target(view.url)
        view.action = tr("HTTP {method}: {host}", method=shown, host=host) if host else tr("HTTP request")
        view.params = [(tr("Method"), shown), (tr("Address"), view.url)]
    elif kind == "preset":
        target = str(raw.get("preset", ""))
        view.preset_target = target
        view.category = tr("System")
        if target in ("next", "prev"):
            view.action = tr("Next preset") if target == "next" else tr("Previous preset")
            view.icon = "refresh"
        else:
            name = presets.title(data, target) if data else target
            view.action = tr("Preset \"{name}\"", name=name)
            view.icon = "layers"
    else:
        view.category, view.action = "?", tr("Unknown action {kind!r}", kind=kind)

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


def preset_title(data: dict, preset_id: str, full: bool = False) -> str:
    """Имя пресета для показа: preset_meta[id].title или сам id, обрезанное (см. presets.title)."""
    return presets.title(data, preset_id, full)


def preset_color(data: dict, preset_id: str) -> Optional[str]:
    return presets.color(data, preset_id)
