"""config.json: пресеты и действия кнопок.

Формат:
{
  "active_preset": "default",
  "presets": {
    "default": {
      "1": { "action": "key",   "keys": "ctrl+shift+m", "label": "Мьют" },
      "3": { "action": "media", "app": "Spotify", "command": "play_pause" },
      "8": { "action": "preset", "preset": "next" }
    }
  }
}
Номера кнопок 1..8, "label" — необязательная подпись для себя.
"preset": "next" / "prev" — соседний пресет по кругу (в порядке ключей), или id конкретного пресета.
GUI добавляет необязательные поля (icon, color, preset_meta, version) — здесь они не читаются.
"""

import copy
import json
import logging
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional, Union

import keys

CONFIG_PATH = Path(__file__).with_name("config.json")

BUTTON_COUNT = 8
MEDIA_COMMANDS = ("play_pause", "play", "pause", "next", "prev")
PRESET_STEPS = ("next", "prev")

log = logging.getLogger("config")


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class KeyAction:
    keys: str                  # как написано в конфиге, для логов
    vks: tuple[int, ...]       # разобранные коды клавиш
    label: str = ""


@dataclass(frozen=True)
class MediaAction:
    app: str
    command: str
    label: str = ""


@dataclass(frozen=True)
class PresetAction:
    target: str                # "next" / "prev" или id пресета
    label: str = ""


Action = Union[KeyAction, MediaAction, PresetAction]


@dataclass
class Config:
    active_preset: str = ""
    buttons: dict[int, Action] = field(default_factory=dict)   # кнопки активного пресета
    presets: list[str] = field(default_factory=list)


def _parse_action(where: str, raw, preset_ids: tuple[str, ...] = ()) -> Action:
    if not isinstance(raw, dict):
        raise ConfigError(f"{where}: ожидался объект {{...}}")
    kind = raw.get("action")
    label = str(raw.get("label", ""))
    if kind == "key":
        text = raw.get("keys")
        try:
            return KeyAction(keys=text, vks=keys.parse_keys(text), label=label)
        except ValueError as exc:
            raise ConfigError(f"{where}: {exc}") from None
    if kind == "media":
        app, command = raw.get("app"), raw.get("command")
        if not isinstance(app, str) or not app.strip():
            raise ConfigError(f"{where}: не указано приложение \"app\"")
        if command not in MEDIA_COMMANDS:
            raise ConfigError(f"{where}: \"command\" должна быть одной из {', '.join(MEDIA_COMMANDS)}")
        return MediaAction(app=app.strip(), command=command, label=label)
    if kind == "preset":
        target = raw.get("preset")
        if target not in PRESET_STEPS and target not in preset_ids:
            raise ConfigError(f"{where}: \"preset\" — next, prev или имя пресета "
                              f"({', '.join(preset_ids)}), а не {target!r}")
        return PresetAction(target=target, label=label)
    raise ConfigError(f"{where}: неизвестное действие {kind!r} (есть: key, media, preset)")


def parse_config(data) -> Config:
    if not isinstance(data, dict):
        raise ConfigError("корень конфига должен быть объектом {...}")
    presets = data.get("presets")
    if not isinstance(presets, dict) or not presets:
        raise ConfigError("нет раздела \"presets\" или он пустой")
    active = data.get("active_preset", next(iter(presets)))
    if active not in presets:
        raise ConfigError(f"active_preset {active!r} не найден среди пресетов: {', '.join(presets)}")

    # Проверяем все пресеты, а не только активный, — чтобы ошибка не всплыла при переключении.
    parsed: dict[str, dict[int, Action]] = {}
    for name, buttons in presets.items():
        if not isinstance(buttons, dict):
            raise ConfigError(f"пресет {name!r}: ожидался объект {{...}}")
        parsed[name] = {}
        for key, raw in buttons.items():
            if not (key.isdigit() and 1 <= int(key) <= BUTTON_COUNT):
                raise ConfigError(f"пресет {name!r}: кнопка {key!r} — номер должен быть от 1 до {BUTTON_COUNT}")
            parsed[name][int(key)] = _parse_action(f"пресет {name!r}, кнопка {key}", raw, tuple(presets))

    return Config(active_preset=active, buttons=parsed[active], presets=list(presets))


def read_json(path: Path = CONFIG_PATH):
    """Прочитать файл как JSON, без проверки содержимого."""
    try:
        # utf-8-sig: Блокнот иногда сохраняет с BOM
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ConfigError(f"не удалось прочитать {path}: {exc}") from None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"ошибка JSON в строке {exc.lineno}, столбце {exc.colno}: {exc.msg}") from None
    return data


def load_config(path: Path = CONFIG_PATH) -> Config:
    return parse_config(read_json(path))


def dump_config(data: dict) -> str:
    """JSON в том же виде, что и ручной config.json: объекты из одних простых значений
    (кнопка, метаданные пресета) — в одну строку, остальное — с отступами."""
    def scalar(value) -> str:
        return json.dumps(value, ensure_ascii=False)

    def fmt(value, level: int) -> str:
        if not isinstance(value, dict):
            return scalar(value)
        if not value:
            return "{}"
        if not any(isinstance(v, (dict, list)) for v in value.values()):
            return "{ " + ", ".join(f"{scalar(k)}: {scalar(v)}" for k, v in value.items()) + " }"
        pad = "  " * (level + 1)
        items = [f"{pad}{scalar(k)}: {fmt(v, level + 1)}" for k, v in value.items()]
        return "{\n" + ",\n".join(items) + "\n" + "  " * level + "}"

    return fmt(data, 0) + "\n"


class ConfigStore:
    """Держит текущий конфиг и сам перечитывает файл, если тот изменился.

    Если в новом файле ошибка — пишет её в лог и продолжает работать со старым.
    """

    def __init__(self, path: Path = CONFIG_PATH):
        self.path = path
        self._lock = threading.Lock()
        self._config = Config()
        self._raw: dict = {}               # исходный JSON последней удачной загрузки (для GUI)
        self._mtime: Optional[float] = None
        self.error: Optional[str] = None   # текст ошибки последней загрузки, None — всё ок
        self.on_change: Optional[Callable[[], None]] = None   # вызывается после каждого перечитывания
        self.reload()

    def _file_mtime(self) -> Optional[float]:
        try:
            return os.stat(self.path).st_mtime
        except OSError:
            return None

    def reload(self) -> bool:
        """Перечитать файл. True — успешно."""
        ok = self._reload()
        if self.on_change:
            self.on_change()
        return ok

    def check_changed(self) -> None:
        """Перечитать, если файл изменился (для периодической проверки)."""
        if self._file_mtime() != self._mtime:
            self.reload()

    def _reload(self) -> bool:
        with self._lock:
            self._mtime = self._file_mtime()
            try:
                data = read_json(self.path)
                self._config = parse_config(data)
                self._raw = data
            except ConfigError as exc:
                self.error = str(exc)
                if self._config.presets:
                    log.error("config.json: %s — работаю с прежними настройками", exc)
                else:
                    log.error("config.json: %s — кнопки не назначены, пока не исправишь файл", exc)
                return False
            self.error = None
            log.info("Конфиг загружен: пресет %r, назначено кнопок: %d",
                     self._config.active_preset, len(self._config.buttons))
            return True

    def get(self) -> Config:
        self.check_changed()
        with self._lock:
            return self._config

    def raw(self) -> dict:
        """Копия исходного JSON, с которым сейчас работают кнопки (с полями, которые парсер не читает:
        icon, color…). Если в файле ошибка — прежняя удачная версия.
        Файл здесь не перепроверяется: GUI узнаёт об изменениях через on_change."""
        with self._lock:
            return copy.deepcopy(self._raw)

    def save(self, data: dict, overwrite_broken: bool = False) -> None:
        """Записать конфиг целиком (из GUI). overwrite_broken — можно и поверх файла с ошибкой
        (импорт целиком заменяет конфиг, этим же можно починить сломанный файл). Ошибки — как у update()."""
        snapshot = copy.deepcopy(data)

        def replace(current: dict) -> None:
            current.clear()
            current.update(snapshot)

        self.update(replace, overwrite_broken)

    def update(self, mutate: Callable[[dict], None], overwrite_broken: bool = False) -> None:
        """Атомарно: взять текущий конфиг, изменить его mutate(data) и записать.

        Чтение и запись — под одной блокировкой, поэтому одновременные правки из окна, трея и
        потока порта (переключение пресета кнопкой) не затирают друг друга.
        ConfigError — данные не прошли проверку или в config.json сейчас ошибка (поверх ручных правок
        не пишем), файл не тронут. OSError — не удалось записать.
        Пишем во временный файл и подменяем им config.json, чтобы при сбое не остался обрезанный файл.
        """
        with self._lock:
            if self.error and not overwrite_broken:
                raise ConfigError(f"в config.json ошибка, сначала исправьте файл: {self.error}")
            data = copy.deepcopy(self._raw)
            mutate(data)
            if "version" not in data:
                data = {"version": 2, **data}
            config = parse_config(data)
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(dump_config(data), encoding="utf-8")
            for attempt in range(5):
                try:
                    os.replace(tmp, self.path)
                    break
                except PermissionError:
                    # файл на миг занят (синхронизация iCloud, антивирус) — пробуем ещё
                    if attempt == 4:
                        raise
                    time.sleep(0.1)
            self._mtime = self._file_mtime()   # чтобы проверка изменений не перечитала наш же файл
            self._config = config
            self._raw = data
            self.error = None
        log.info("Конфиг сохранён: пресет %r, назначено кнопок: %d", config.active_preset, len(config.buttons))
        if self.on_change:
            self.on_change()
