"""Операции над пресетами в «сыром» config.json (dict), без Qt.

Ключ пресета в "presets" — неизменный id; имя и цвет — в "preset_meta" (старый конфиг без него
читается: имя = id). Порядок пресетов = порядок ключей в JSON — по нему идёт «следующий пресет».
Функции меняют data на месте; вызывать внутри ConfigStore.update(...), чтобы запись была атомарной.
"""

import copy
import re
from typing import Optional

from i18n import tr

DEFAULT_COLORS = ("#8EA6FF", "#5CC8F0", "#F5B84B", "#5BD08A", "#A78BFA", "#FF6B6B", "#ECEDEF")


def ids(data: dict) -> list[str]:
    presets = data.get("presets")
    return list(presets) if isinstance(presets, dict) else []


def active(data: dict) -> Optional[str]:
    all_ids = ids(data)
    current = data.get("active_preset")
    return current if current in all_ids else (all_ids[0] if all_ids else None)


def _meta(data: dict, preset_id: str) -> dict:
    meta = data.get("preset_meta")
    if isinstance(meta, dict) and isinstance(meta.get(preset_id), dict):
        return meta[preset_id]
    return {}


PRESET_NAME_MAX = 24   # длина названия при вводе; более длинное (старый конфиг) показывается с «…»


def title(data: dict, preset_id: str, full: bool = False) -> str:
    """Имя для показа, обрезанное до PRESET_NAME_MAX с «…» (full=True — как в конфиге)."""
    value = _meta(data, preset_id).get("title")
    name = value.strip() if isinstance(value, str) and value.strip() else preset_id
    return name if full or len(name) <= PRESET_NAME_MAX else name[:PRESET_NAME_MAX - 1] + "…"


def color(data: dict, preset_id: str) -> Optional[str]:
    value = _meta(data, preset_id).get("color")
    return value if isinstance(value, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", value) else None


def next_color(data: dict) -> str:
    """Цвет для нового пресета — первый ещё не занятый."""
    used = {color(data, pid) for pid in ids(data)}
    return next((c for c in DEFAULT_COLORS if c not in used), DEFAULT_COLORS[0])


def _new_id(data: dict) -> str:
    existing = set(ids(data))
    n = len(existing) + 1
    while f"preset{n}" in existing:
        n += 1
    return f"preset{n}"


def _set_meta(data: dict, preset_id: str, name: str, preset_color: Optional[str]) -> None:
    meta = data.get("preset_meta")
    if not isinstance(meta, dict):
        meta = data["preset_meta"] = {}
    entry = meta.setdefault(preset_id, {})
    entry["title"] = name.strip()
    if preset_color:
        entry["color"] = preset_color
    else:
        entry.pop("color", None)


def create(data: dict, name: str, preset_color: Optional[str], copy_from: Optional[str] = None) -> str:
    """Новый пресет в конце списка: пустой или копия copy_from. Вернуть его id."""
    preset_id = _new_id(data)
    source = data["presets"].get(copy_from, {}) if copy_from else {}
    data["presets"][preset_id] = copy.deepcopy(source)
    _set_meta(data, preset_id, name, preset_color)
    return preset_id


def update_meta(data: dict, preset_id: str, name: str, preset_color: Optional[str]) -> None:
    if preset_id not in ids(data):
        raise KeyError(preset_id)
    _set_meta(data, preset_id, name, preset_color)


def references(data: dict, preset_id: str) -> list[tuple[str, str]]:
    """Кнопки (пресет, номер), которые переключают на этот пресет (действие "preset", этап 4b)."""
    found = []
    for pid, buttons in data.get("presets", {}).items():
        for number, button in buttons.items():
            if isinstance(button, dict) and button.get("action") == "preset" and button.get("preset") == preset_id:
                found.append((pid, number))
    return found


def delete(data: dict, preset_id: str) -> None:
    """Удалить пресет. Последний удалить нельзя (ValueError). Если он был активным — активным
    становится соседний; кнопки «переключить на этот пресет» в других пресетах очищаются."""
    all_ids = ids(data)
    if preset_id not in all_ids:
        raise KeyError(preset_id)
    if len(all_ids) == 1:
        raise ValueError(tr("cannot delete the only preset"))
    index = all_ids.index(preset_id)
    for pid, number in references(data, preset_id):
        data["presets"][pid].pop(number, None)
    del data["presets"][preset_id]
    meta = data.get("preset_meta")
    if isinstance(meta, dict):
        meta.pop(preset_id, None)
    if data.get("active_preset") == preset_id or data.get("active_preset") not in data["presets"]:
        remaining = ids(data)
        data["active_preset"] = remaining[min(index, len(remaining) - 1)]


def move(data: dict, preset_id: str, delta: int) -> None:
    """Сдвинуть пресет в порядке переключения на delta позиций (−1 — левее)."""
    order = ids(data)
    index = order.index(preset_id)
    new_index = max(0, min(len(order) - 1, index + delta))
    if new_index == index:
        return
    order.insert(new_index, order.pop(index))
    data["presets"] = {pid: data["presets"][pid] for pid in order}


def set_active(data: dict, preset_id: str) -> None:
    if preset_id not in ids(data):
        raise KeyError(preset_id)
    data["active_preset"] = preset_id


def resolve(data: dict, target: str) -> str:
    """"next" / "prev" — соседний по кругу от активного; иначе — id пресета."""
    order = ids(data)
    if target in ("next", "prev"):
        index = order.index(active(data))
        return order[(index + (1 if target == "next" else -1)) % len(order)]
    if target not in order:
        raise KeyError(target)
    return target
