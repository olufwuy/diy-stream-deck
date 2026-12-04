"""config.json: пресеты и действия кнопок.

Формат:
{
  "active_preset": "default",
  "presets": {
    "default": {
      "1": { "action": "key",   "keys": "ctrl+shift+m", "label": "Мьют" },
      "3": { "action": "media", "app": "Spotify", "command": "play_pause" },
      "4": { "action": "audio", "command": "volume_up", "app": "spotify", "step": 5 },
      "8": { "action": "preset", "preset": "next" }
    }
  }
}
Номера кнопок 1..8, "label" — необязательная подпись для себя.
"preset": "next" / "prev" — соседний пресет по кругу (в порядке ключей), или id конкретного пресета.
{"action": "text", "text": "Привет!"} — напечатать текст; {"action": "macro", "macro": "<id>"} — выполнить
макрос из раздела "macros": {"<id>": {"title": "...", "steps": [шаги]}}, шаги:
  {"type": "keys", "keys": "ctrl+c"} · {"type": "text", "text": "..."} · {"type": "delay", "ms": 200}
{"action": "audio", "command": ...} — звук Windows: "mic_mute" (микрофон по умолчанию), а также "app_mute",
"volume_up", "volume_down" для программы "app" (часть имени exe); "step" — шаг громкости в %, по умолчанию 5.
{"action": "obs", "command": "stream" | "record" | "scene" | "source_mute", "target": "..."} — OBS;
"target" — имя сцены (scene) или источника звука (source_mute). Адрес и пароль OBS — в settings.json.
{"action": "launch", "path": "<exe/lnk/bat/любой файл>", "args": "<аргументы, необязательно>"} — запустить;
{"action": "open", "target": "<URL с любой схемой, папка или файл>"} — открыть. В path / target раскрываются
%ПЕРЕМЕННЫЕ%; пустое значение допустимо (кнопка просто не сработает); существование пути не проверяется (конфиг переносят между ПК).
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

import audio
import keys
import obs

CONFIG_PATH = Path(__file__).with_name("config.json")

BUTTON_COUNT = 8
MEDIA_COMMANDS = ("play_pause", "play", "pause", "next", "prev")
PRESET_STEPS = ("next", "prev")
MAX_DELAY_MS = 60_000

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


@dataclass(frozen=True)
class MacroStep:
    kind: str                  # "keys" | "text" | "delay"
    keys: str = ""             # для keys — как в конфиге
    vks: tuple[int, ...] = ()  # для keys — разобранные коды
    text: str = ""             # для text
    ms: int = 0                # для delay


@dataclass(frozen=True)
class TextAction:
    text: str
    label: str = ""


@dataclass(frozen=True)
class MacroAction:
    macro: str                         # id макроса
    steps: tuple[MacroStep, ...]       # шаги уже разобраны — выполнять можно сразу
    label: str = ""


@dataclass(frozen=True)
class AudioAction:
    command: str               # из audio.COMMANDS
    app: str = ""              # для всех, кроме mic_mute
    step: int = audio.DEFAULT_STEP
    label: str = ""


@dataclass(frozen=True)
class ObsAction:
    command: str               # из obs.COMMANDS
    target: str = ""           # сцена или источник
    label: str = ""


@dataclass(frozen=True)
class LaunchAction:
    path: str
    args: str = ""
    label: str = ""


@dataclass(frozen=True)
class OpenAction:
    target: str
    label: str = ""


Action = Union[KeyAction, MediaAction, PresetAction, TextAction, MacroAction, AudioAction, ObsAction,
               LaunchAction, OpenAction]


@dataclass
class Config:
    active_preset: str = ""
    buttons: dict[int, Action] = field(default_factory=dict)   # кнопки активного пресета
    presets: list[str] = field(default_factory=list)


def _parse_steps(where: str, raw) -> tuple[MacroStep, ...]:
    if not isinstance(raw, list):
        raise ConfigError(f"{where}: \"steps\" должен быть списком [...]")
    steps = []
    for i, step in enumerate(raw, 1):
        at = f"{where}, шаг {i}"
        if not isinstance(step, dict):
            raise ConfigError(f"{at}: ожидался объект {{...}}")
        kind = step.get("type")
        if kind == "keys":
            try:
                steps.append(MacroStep("keys", keys=step.get("keys"), vks=keys.parse_keys(step.get("keys"))))
            except ValueError as exc:
                raise ConfigError(f"{at}: {exc}") from None
        elif kind == "text":
            text = step.get("text")
            if not isinstance(text, str) or not text:
                raise ConfigError(f"{at}: пустой текст")
            steps.append(MacroStep("text", text=text))
        elif kind == "delay":
            ms = step.get("ms")
            if not isinstance(ms, int) or isinstance(ms, bool) or not 0 <= ms <= MAX_DELAY_MS:
                raise ConfigError(f"{at}: пауза \"ms\" — целое число от 0 до {MAX_DELAY_MS}")
            steps.append(MacroStep("delay", ms=ms))
        else:
            raise ConfigError(f"{at}: неизвестный шаг {kind!r} (есть: keys, text, delay)")
    return tuple(steps)


def parse_macros(data: dict) -> dict[str, tuple[MacroStep, ...]]:
    """Раздел "macros" (необязательный): id → разобранные шаги."""
    macros = data.get("macros", {})
    if not isinstance(macros, dict):
        raise ConfigError("\"macros\" должен быть объектом {...}")
    result = {}
    for macro_id, macro in macros.items():
        if not isinstance(macro, dict):
            raise ConfigError(f"макрос {macro_id!r}: ожидался объект {{...}}")
        result[macro_id] = _parse_steps(f"макрос {macro_id!r}", macro.get("steps", []))
    return result


def _parse_action(where: str, raw, preset_ids: tuple[str, ...] = (),
                  macros: Optional[dict[str, tuple[MacroStep, ...]]] = None) -> Action:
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
    if kind == "text":
        text = raw.get("text")
        if not isinstance(text, str) or not text:
            raise ConfigError(f"{where}: пустой текст \"text\"")
        return TextAction(text=text, label=label)
    if kind == "macro":
        macro_id = raw.get("macro")
        macros = macros or {}
        if macro_id not in macros:
            known = ", ".join(macros) or "макросов нет"
            raise ConfigError(f"{where}: макрос {macro_id!r} не найден ({known})")
        return MacroAction(macro=macro_id, steps=macros[macro_id], label=label)
    if kind == "audio":
        command = raw.get("command")
        if command not in audio.COMMANDS:
            raise ConfigError(f"{where}: \"command\" должна быть одной из {', '.join(audio.COMMANDS)}")
        if command == "mic_mute":
            return AudioAction(command=command, label=label)
        app = raw.get("app")
        if not isinstance(app, str) or not app.strip():
            raise ConfigError(f"{where}: не указано приложение \"app\"")
        step = raw.get("step", audio.DEFAULT_STEP)
        if not isinstance(step, int) or isinstance(step, bool) or not 1 <= step <= 100:
            raise ConfigError(f"{where}: шаг громкости \"step\" — целое число от 1 до 100")
        return AudioAction(command=command, app=app.strip(), step=step, label=label)
    if kind == "obs":
        command = raw.get("command")
        if command not in obs.COMMANDS:
            raise ConfigError(f"{where}: \"command\" должна быть одной из {', '.join(obs.COMMANDS)}")
        if command not in obs.TARGET_COMMANDS:
            return ObsAction(command=command, label=label)
        target = raw.get("target")
        if not isinstance(target, str) or not target.strip():
            raise ConfigError(f"{where}: не указана сцена или источник \"target\"")
        return ObsAction(command=command, target=target, label=label)   # имя в OBS — как есть
    if kind == "launch":
        path, args = raw.get("path"), raw.get("args", "")
        if not isinstance(path, str):      # пустая строка допустима: поле заполнят позже
            raise ConfigError(f"{where}: \"path\" должен быть строкой")
        if not isinstance(args, str):
            raise ConfigError(f"{where}: \"args\" должен быть строкой")
        return LaunchAction(path=path.strip(), args=args, label=label)
    if kind == "open":
        target = raw.get("target")
        if not isinstance(target, str):    # пустая строка допустима: поле заполнят позже
            raise ConfigError(f"{where}: \"target\" должен быть строкой")
        return OpenAction(target=target.strip(), label=label)
    raise ConfigError(f"{where}: неизвестное действие {kind!r} "
                      "(есть: key, media, preset, text, macro, audio, obs, launch, open)")


def parse_config(data) -> Config:
    if not isinstance(data, dict):
        raise ConfigError("корень конфига должен быть объектом {...}")
    presets = data.get("presets")
    if not isinstance(presets, dict) or not presets:
        raise ConfigError("нет раздела \"presets\" или он пустой")
    active = data.get("active_preset", next(iter(presets)))
    if active not in presets:
        raise ConfigError(f"active_preset {active!r} не найден среди пресетов: {', '.join(presets)}")

    macros = parse_macros(data)

    # Проверяем все пресеты, а не только активный, — чтобы ошибка не всплыла при переключении.
    parsed: dict[str, dict[int, Action]] = {}
    for name, buttons in presets.items():
        if not isinstance(buttons, dict):
            raise ConfigError(f"пресет {name!r}: ожидался объект {{...}}")
        parsed[name] = {}
        for key, raw in buttons.items():
            if not (key.isdigit() and 1 <= int(key) <= BUTTON_COUNT):
                raise ConfigError(f"пресет {name!r}: кнопка {key!r} — номер должен быть от 1 до {BUTTON_COUNT}")
            parsed[name][int(key)] = _parse_action(f"пресет {name!r}, кнопка {key}", raw, tuple(presets), macros)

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
