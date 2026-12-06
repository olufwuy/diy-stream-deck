"""Операции над макросами в «сыром» config.json (dict), без Qt.

Раздел "macros": {"<id>": {"title": "Подпись к письму", "steps": [шаги]}}; ключ — неизменный id,
имя — в "title". Кнопка ссылается на макрос: {"action": "macro", "macro": "<id>"}.
Функции меняют data на месте; вызывать внутри ConfigStore.update(...), чтобы запись была атомарной.
"""

import copy
from typing import Optional

from i18n import tr


def default_steps() -> list[dict]:
    return [{"type": "text", "text": tr("Hello!")}]


def _macros(data: dict) -> dict:
    macros = data.get("macros")
    return macros if isinstance(macros, dict) else {}


def ids(data: dict) -> list[str]:
    return list(_macros(data))


def title(data: dict, macro_id: str) -> str:
    macro = _macros(data).get(macro_id)
    value = macro.get("title") if isinstance(macro, dict) else None
    return value.strip() if isinstance(value, str) and value.strip() else macro_id


def steps(data: dict, macro_id: str) -> list[dict]:
    macro = _macros(data).get(macro_id)
    value = macro.get("steps") if isinstance(macro, dict) else None
    return list(value) if isinstance(value, list) else []


def _new_id(data: dict) -> str:
    existing = set(ids(data))
    n = len(existing) + 1
    while f"macro{n}" in existing:
        n += 1
    return f"macro{n}"


def next_title(data: dict) -> str:
    """«Macro N» — первый свободный номер."""
    taken = {title(data, mid) for mid in ids(data)}
    n = 1
    while tr("Macro {n}", n=n) in taken:
        n += 1
    return tr("Macro {n}", n=n)


def create(data: dict, name: Optional[str] = None, macro_steps: Optional[list] = None) -> str:
    """Новый макрос в конце списка. Вернуть его id."""
    macro_id = _new_id(data)
    if not isinstance(data.get("macros"), dict):
        data["macros"] = {}
    data["macros"][macro_id] = {"title": (name or next_title(data)).strip(),
                                "steps": copy.deepcopy(macro_steps if macro_steps is not None else default_steps())}
    return macro_id


def duplicate(data: dict, macro_id: str) -> str:
    return create(data, tr("{name} (copy)", name=title(data, macro_id)), steps(data, macro_id))


def rename(data: dict, macro_id: str, name: str) -> None:
    data["macros"][macro_id]["title"] = name.strip()


def set_steps(data: dict, macro_id: str, macro_steps: list) -> None:
    data["macros"][macro_id]["steps"] = copy.deepcopy(macro_steps)


def references(data: dict, macro_id: str) -> list[tuple[str, str]]:
    """Кнопки (пресет, номер), которые запускают этот макрос."""
    found = []
    for preset_id, buttons in data.get("presets", {}).items():
        for number, button in buttons.items():
            if isinstance(button, dict) and button.get("action") == "macro" and button.get("macro") == macro_id:
                found.append((preset_id, number))
    return found


def delete(data: dict, macro_id: str) -> None:
    """Удалить макрос; кнопки, которые его запускали, очищаются (иначе конфиг не пройдёт проверку)."""
    for preset_id, number in references(data, macro_id):
        data["presets"][preset_id].pop(number, None)
    _macros(data).pop(macro_id, None)
    if not data.get("macros"):
        data.pop("macros", None)


def describe_step(step: dict) -> str:
    """Коротко для списка: «Ctrl+C», «Текст: Привет…», «Пауза 200 мс»."""
    kind = step.get("type")
    if kind == "keys":
        return tr("Keys {keys}", keys=step.get("keys", ""))
    if kind == "text":
        text = str(step.get("text", "")).replace("\n", " ⏎ ")
        return tr("Text \"{text}\"", text=f"{text[:24]}{'…' if len(text) > 24 else ''}")
    if kind == "delay":
        return tr("Pause {ms} ms", ms=step.get("ms", 0))
    return "?"
