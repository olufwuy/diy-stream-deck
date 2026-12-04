"""Каталог действий для окна выбора (категории и тексты — из ActionPicker.dc.html).

Каждое действие либо доступно сейчас (и знает, как превратиться в кнопку config.json),
либо помечено, на каком этапе появится: в окне оно видно, но выбрать его нельзя.
Важно: доступным делаем только то, что понимает config.py — иначе сохранение не пройдёт проверку.
"""

from dataclasses import dataclass
from typing import Optional

import audio
import macros
import presets
from gui.describe import ButtonView

# Поля, которые зависят от типа действия; остальные (подпись, иконка, цвет…) при смене действия сохраняются.
ACTION_FIELDS = ("action", "keys", "app", "command", "preset", "text", "macro", "step", "target", "path", "args")
DEFAULT_TEXT = "Привет!"

DEFAULT_KEY = "f13"
DEFAULT_COMBO = "ctrl+shift+m"
DEFAULT_MEDIA_KEY = "play_pause"
DEFAULT_MEDIA_APP = "spotify"
OBS_DEFAULT_TARGETS = {"scene": "Сцена", "source_mute": "Mic/Aux"}   # настоящее имя выбирают из списка OBS

# Системные медиаклавиши (имена из keys.py) — для списка в панели кнопки.
MEDIA_KEYS = [
    ("play_pause", "Пауза / воспроизведение"),
    ("next_track", "Следующий трек"),
    ("prev_track", "Предыдущий трек"),
    ("stop_media", "Стоп"),
    ("volume_mute", "Без звука"),
    ("volume_up", "Громкость +"),
    ("volume_down", "Громкость −"),
]


@dataclass(frozen=True)
class ActionSpec:
    id: str
    name: str
    desc: str = ""
    key: bool = False                  # метка KEY: сможет работать без программы (режим key в прошивке)
    stage: Optional[str] = None        # None — доступно сейчас; иначе «этап 7» и т.п.

    @property
    def available(self) -> bool:
        return self.stage is None


@dataclass(frozen=True)
class Category:
    id: str
    name: str
    hint: str
    actions: tuple[ActionSpec, ...]


CATEGORIES = (
    Category("kb", "Клавиатура", "Нажатие клавиш как на обычной клавиатуре", (
        ActionSpec("key_single", "Клавиша", "Любая клавиша, например F13", key=True),
        ActionSpec("key_combo", "Комбинация клавиш", "Например Alt+Tab, Ctrl+Shift+M", key=True),
        ActionSpec("media_key", "Медиаклавиша", "Пауза, громкость, следующий трек — для всей системы", key=True),
        ActionSpec("text_macro", "Текстовый макрос",
                   "Напечатать заданный текст: любой язык, эмодзи, переносы строк"),
        ActionSpec("macro", "Макрос", "Цепочка шагов: клавиши, текст, паузы — из раздела «Макросы»"),
    )),
    Category("media", "Медиа", "Управление плеером в конкретном приложении — даже если играют несколько", (
        ActionSpec("media_play_pause", "Пауза / воспроизведение", "В выбранном приложении: Spotify, браузер…"),
        ActionSpec("media_next", "Следующий трек", "В выбранном приложении"),
        ActionSpec("media_prev", "Предыдущий трек", "В выбранном приложении"),
    )),
    Category("audio", "Звук", "Громкость и мьют отдельно для каждого приложения", (
        ActionSpec("mic_mute", "Мьют микрофона", "Микрофон Windows по умолчанию; о состоянии скажет уведомление"),
        ActionSpec("app_mute", "Мьют приложения", "Например браузер или игра"),
        ActionSpec("app_volume", "Громкость приложения", "Шаг вверх или вниз"),
    )),
    Category("obs", "OBS", "Через obs-websocket — подключение настраивается в «Интеграциях»", (
        ActionSpec("obs_stream", "Старт / стоп стрима", "С подтверждением двойным нажатием"),
        ActionSpec("obs_record", "Старт / стоп записи"),
        ActionSpec("obs_scene", "Переключить сцену", "Выбор из сцен OBS"),
        ActionSpec("obs_source_mute", "Мьют источника", "Микрофон, звук рабочего стола…"),
    )),
    Category("discord", "Discord", "Через горячие клавиши, назначенные в самом Discord", (
        ActionSpec("discord_mute", "Заглушить микрофон", "Горячая клавиша из настроек Discord", key=True),
        ActionSpec("discord_deafen", "Отключить звук", "Горячая клавиша из настроек Discord", key=True),
    )),
    Category("svc", "Сервисы", "Сторонние сервисы — возможности зависят от их API", (
        ActionSpec("donationalerts", "DonationAlerts", "Действия появятся после подключения в «Интеграциях»",
                   stage="этап 8"),
        ActionSpec("http", "HTTP-запрос", "Отправить запрос на адрес любого сервиса с API", stage="этап 8"),
    )),
    Category("sys", "Система", "Программы, ссылки и пресеты", (
        ActionSpec("launch", "Запустить программу", "Путь к .exe, .lnk, .bat или любому файлу и аргументы"),
        ActionSpec("open_url", "Открыть ссылку или папку", "Адрес сайта, папка или файл — откроется как по двойному клику"),
        ActionSpec("preset_switch", "Переключить на пресет", "Конкретный пресет"),
        ActionSpec("preset_next", "Следующий пресет", "По кругу, в порядке карточек в «Пресетах»"),
        ActionSpec("preset_prev", "Предыдущий пресет", "По кругу в обратную сторону"),
    )),
)

SPECS = {spec.id: spec for cat in CATEGORIES for spec in cat.actions}


def category_of(action_id: str) -> Category:
    return next(cat for cat in CATEGORIES if any(a.id == action_id for a in cat.actions))


def current_action_id(view: ButtonView) -> Optional[str]:
    """Какое действие каталога сейчас у кнопки — чтобы окно открылось на нём."""
    if view.kind == "key":
        if view.action == "Медиаклавиша":
            return "media_key"
        return "key_combo" if len(view.keycaps) > 1 else "key_single"
    if view.kind == "media":
        return {"next": "media_next", "prev": "media_prev"}.get(view.command, "media_play_pause")
    if view.kind == "audio":
        return view.command if view.command in ("mic_mute", "app_mute") else "app_volume"
    if view.kind == "obs":
        return f"obs_{view.command}"
    if view.kind == "text":
        return "text_macro"
    if view.kind == "macro":
        return "macro"
    if view.kind in ("launch", "open"):
        return "launch" if view.kind == "launch" else "open_url"
    if view.kind == "preset":
        return {"next": "preset_next", "prev": "preset_prev"}.get(view.preset_target, "preset_switch")
    return None


def build_button(action_id: str, old: dict, data: Optional[dict] = None, current_preset: Optional[str] = None) -> dict:
    """Новая кнопка для config.json из выбранного действия. Подпись, иконка, цвет и прочие поля
    старой кнопки сохраняются; подходящие параметры старого действия — тоже (например, приложение).
    data и current_preset нужны «Переключить на пресет»: по умолчанию — первый пресет, кроме текущего."""
    rest = {k: v for k, v in old.items() if k not in ACTION_FIELDS}
    old_keys = old.get("keys", "") if old.get("action") == "key" else ""
    parts = [p for p in old_keys.split("+") if p.strip()]

    if action_id == "key_single":
        return {"action": "key", "keys": old_keys if len(parts) == 1 else DEFAULT_KEY, **rest}
    if action_id == "key_combo":
        return {"action": "key", "keys": old_keys if len(parts) > 1 else DEFAULT_COMBO, **rest}
    if action_id == "media_key":
        keep = len(parts) == 1 and parts[0].strip().lower() in dict(MEDIA_KEYS)
        return {"action": "key", "keys": old_keys if keep else DEFAULT_MEDIA_KEY, **rest}
    if action_id in ("media_play_pause", "media_next", "media_prev"):
        app = old.get("app") if old.get("action") in ("media", "audio") else DEFAULT_MEDIA_APP
        command = action_id.removeprefix("media_")
        return {"action": "media", "app": app or DEFAULT_MEDIA_APP, "command": command, **rest}
    if action_id.startswith("obs_"):
        command = action_id.removeprefix("obs_")
        result = {"action": "obs", "command": command}
        if command in OBS_DEFAULT_TARGETS:
            same = old.get("action") == "obs" and old.get("command") == command
            result["target"] = old.get("target") if same else OBS_DEFAULT_TARGETS[command]
        return {**result, **rest}
    if action_id == "mic_mute":
        rest.setdefault("icon", "mic_off")
        return {"action": "audio", "command": "mic_mute", **rest}
    if action_id in ("app_mute", "app_volume"):
        app = old.get("app") if old.get("action") in ("media", "audio") else None
        result = {"action": "audio", "command": "app_mute", "app": app or DEFAULT_MEDIA_APP}
        if action_id == "app_volume":
            down = old.get("command") == "volume_down"
            result["command"] = "volume_down" if down else "volume_up"
            result["step"] = old.get("step") or audio.DEFAULT_STEP
        return {**result, **rest}
    if action_id in ("discord_mute", "discord_deafen"):
        mute = action_id == "discord_mute"
        rest.setdefault("icon", "headphones" if mute else "volume_off")
        if not str(rest.get("label", "")).strip():
            rest["label"] = "Discord" if mute else "Discord звук"
        keys = old_keys or (DEFAULT_COMBO if mute else "ctrl+shift+d")
        return {"action": "key", "keys": keys, **rest}
    if action_id == "macro":
        all_macros = macros.ids(data or {})
        old_macro = old.get("macro") if old.get("action") == "macro" else None
        target = old_macro if old_macro in all_macros else (all_macros[0] if all_macros else None)
        if target is None:
            raise ValueError("макросов ещё нет")
        return {"action": "macro", "macro": target, **rest}
    if action_id == "text_macro":
        text = old.get("text") if old.get("action") == "text" else None
        return {"action": "text", "text": text or DEFAULT_TEXT, **rest}
    if action_id == "launch":
        same = old.get("action") == "launch"
        result = {"action": "launch", "path": old.get("path", "") if same else ""}
        if same and old.get("args"):
            result["args"] = old["args"]
        return {**result, **rest}
    if action_id == "open_url":
        same = old.get("action") == "open"
        return {"action": "open", "target": old.get("target", "") if same else "", **rest}
    if action_id in ("preset_next", "preset_prev"):
        return {"action": "preset", "preset": action_id.removeprefix("preset_"), **rest}
    if action_id == "preset_switch":
        ids = presets.ids(data or {})
        old_target = old.get("preset") if old.get("action") == "preset" else None
        if old_target in ids:
            target = old_target
        else:
            target = next((pid for pid in ids if pid != current_preset), current_preset or (ids[0] if ids else None))
        if target is None:
            raise ValueError("нет пресетов, на которые можно переключить")
        return {"action": "preset", "preset": target, **rest}
    raise ValueError(f"действие {action_id!r} пока нельзя назначить")
