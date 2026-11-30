"""Каталог действий для окна выбора (категории и тексты — из ActionPicker.dc.html).

Каждое действие либо доступно сейчас (и знает, как превратиться в кнопку config.json),
либо помечено, на каком этапе появится: в окне оно видно, но выбрать его нельзя.
Важно: доступным делаем только то, что понимает config.py — иначе сохранение не пройдёт проверку.
"""

from dataclasses import dataclass
from typing import Optional

from gui.describe import ButtonView

# Поля, которые зависят от типа действия; остальные (подпись, иконка, цвет…) при смене действия сохраняются.
ACTION_FIELDS = ("action", "keys", "app", "command")

DEFAULT_KEY = "f13"
DEFAULT_COMBO = "ctrl+shift+m"
DEFAULT_MEDIA_KEY = "play_pause"
DEFAULT_MEDIA_APP = "spotify"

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
        ActionSpec("text_macro", "Текстовый макрос", "Вставить заранее заданный текст", stage="позже"),
    )),
    Category("media", "Медиа", "Управление плеером в конкретном приложении — даже если играют несколько", (
        ActionSpec("media_play_pause", "Пауза / воспроизведение", "В выбранном приложении: Spotify, браузер…"),
        ActionSpec("media_next", "Следующий трек", "В выбранном приложении"),
        ActionSpec("media_prev", "Предыдущий трек", "В выбранном приложении"),
    )),
    Category("audio", "Звук", "Громкость и мьют отдельно для каждого приложения", (
        ActionSpec("mic_mute", "Мьют микрофона", "Устройство ввода Windows, с обратной связью", stage="этап 7"),
        ActionSpec("app_mute", "Мьют приложения", "Например браузер или игра", stage="этап 7"),
        ActionSpec("app_volume", "Громкость приложения", "Шаг вверх или вниз", stage="этап 7"),
    )),
    Category("obs", "OBS", "Через obs-websocket — со статусом для подсветки", (
        ActionSpec("obs_stream", "Старт / стоп стрима", "С подтверждением двойным нажатием", stage="этап 7"),
        ActionSpec("obs_record", "Старт / стоп записи", stage="этап 7"),
        ActionSpec("obs_scene", "Переключить сцену", "Выбор из сцен OBS", stage="этап 7"),
        ActionSpec("obs_source_mute", "Мьют источника", "Микрофон, звук рабочего стола…", stage="этап 7"),
    )),
    Category("discord", "Discord", "Через горячие клавиши, назначенные в самом Discord", (
        ActionSpec("discord_mute", "Заглушить микрофон", "Горячая клавиша из настроек Discord", key=True),
        ActionSpec("discord_deafen", "Отключить звук", "Горячая клавиша из настроек Discord", key=True),
    )),
    Category("svc", "Сервисы", "Сторонние сервисы — возможности зависят от их API", (
        ActionSpec("donationalerts", "DonationAlerts", "Действия появятся после подключения в «Интеграциях»",
                   stage="этап 7"),
        ActionSpec("http", "HTTP-запрос", "Отправить запрос на адрес любого сервиса с API", stage="этап 7"),
    )),
    Category("sys", "Система", "Программы, ссылки и пресеты", (
        ActionSpec("launch", "Запустить программу", "Путь к .exe и аргументы", stage="позже"),
        ActionSpec("open_url", "Открыть ссылку или папку", stage="позже"),
        ActionSpec("preset_switch", "Переключить на пресет", "Конкретный пресет", stage="этап 4"),
        ActionSpec("preset_next", "Следующий пресет", "По кругу", stage="этап 4"),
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
    return None


def build_button(action_id: str, old: dict) -> dict:
    """Новая кнопка для config.json из выбранного действия. Подпись, иконка, цвет и прочие поля
    старой кнопки сохраняются; подходящие параметры старого действия — тоже (например, приложение)."""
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
        app = old.get("app") if old.get("action") == "media" else DEFAULT_MEDIA_APP
        command = action_id.removeprefix("media_")
        return {"action": "media", "app": app or DEFAULT_MEDIA_APP, "command": command, **rest}
    if action_id in ("discord_mute", "discord_deafen"):
        mute = action_id == "discord_mute"
        rest.setdefault("icon", "headphones" if mute else "volume_off")
        if not str(rest.get("label", "")).strip():
            rest["label"] = "Discord" if mute else "Discord звук"
        keys = old_keys or (DEFAULT_COMBO if mute else "ctrl+shift+d")
        return {"action": "key", "keys": keys, **rest}
    raise ValueError(f"действие {action_id!r} пока нельзя назначить")
