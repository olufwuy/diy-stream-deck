"""Назначения кнопок для платы в режиме KEY (без Qt).

Плата умеет сама нажимать HID-клавишу: `K<n> <mods hex2> <key hex2>`, медиаклавишу
`C<n> <usage hex4>`, а `E<n>` возвращает кнопке режим event (действие выполняет программа).
Решение «K/C или E» принимается здесь, одной функцией, и для отправки, и для пропуска действия.
"""

import logging

import keys
from presets import active

log = logging.getLogger("hidmap")

BUTTON_COUNT = 8

# GP кнопок 1..8; на плате разрешены GP0-22 и GP26-28 (23, 24, 25 заняты SMPS, VBUS, светодиодом)
DEFAULT_PINS = [2, 3, 4, 5, 6, 7, 8, 9]
ALLOWED_PINS = frozenset(range(0, 23)) | {26, 27, 28}

# VK -> бит модификатора HID (только левые)
_MODS = {0xA2: 0x01, 0xA0: 0x02, 0xA4: 0x04, 0x5B: 0x08}
# VK медиаклавиши -> usage Consumer Control
_CONSUMER = {0xAF: 0xE9, 0xAE: 0xEA, 0xAD: 0xE2, 0xB3: 0xCD, 0xB0: 0xB5, 0xB1: 0xB6, 0xB2: 0xB7}

# VK обычной клавиши -> HID usage (страница клавиатуры)
_HID = {vk: 0x04 + vk - 0x41 for vk in range(0x41, 0x5B)}                # a..z
_HID.update({0x31 + i: 0x1E + i for i in range(9)})                      # 1..9
_HID[0x30] = 0x27                                                        # 0
_HID.update({0x70 + i: 0x3A + i for i in range(12)})                     # f1..f12
_HID.update({0x7C + i: 0x68 + i for i in range(12)})                     # f13..f24
_HID.update({0x61 + i: 0x59 + i for i in range(9)})                      # num1..num9
_HID.update({
    0x0D: 0x28, 0x1B: 0x29, 0x08: 0x2A, 0x09: 0x2B, 0x20: 0x2C,
    0xBD: 0x2D, 0xBB: 0x2E, 0xDB: 0x2F, 0xDD: 0x30, 0xDC: 0x31, 0xBA: 0x33, 0xDE: 0x34,
    0xC0: 0x35, 0xBC: 0x36, 0xBE: 0x37, 0xBF: 0x38,
    0x14: 0x39, 0x2C: 0x46, 0x91: 0x47, 0x13: 0x48, 0x2D: 0x49, 0x24: 0x4A, 0x21: 0x4B,
    0x2E: 0x4C, 0x23: 0x4D, 0x22: 0x4E, 0x27: 0x4F, 0x25: 0x50, 0x28: 0x51, 0x26: 0x52,
    0x90: 0x53, 0x6F: 0x54, 0x6A: 0x55, 0x6D: 0x56, 0x6B: 0x57, 0x60: 0x62, 0x6E: 0x63,
    0x5D: 0x65,
})


def _command(raw, number: int) -> str:
    """Строка команды для кнопки; ValueError с причиной, если режим key ей не подходит."""
    if not isinstance(raw, dict) or raw.get("action") != "key":
        raise ValueError("not a key action")
    try:
        vks = keys.parse_keys(raw.get("keys"))
    except ValueError as exc:
        raise ValueError(str(exc)) from None
    mods = 0
    plain = []
    for vk in vks:
        if vk in _MODS:
            mods |= _MODS[vk]
        else:
            plain.append(vk)
    if len(plain) != 1:
        raise ValueError("needs exactly one non-modifier key")
    vk = plain[0]
    if vk in _CONSUMER:
        if mods:
            raise ValueError("media key with modifiers")
        return f"C{number} {_CONSUMER[vk]:04X}"
    if vk not in _HID:
        raise ValueError("key has no HID code")
    return f"K{number} {mods:02X} {_HID[vk]:02X}"


def can_run_on_device(raw) -> bool:
    """Действие кнопки можно отдать плате (то же правило, что в button_command), режим не смотрим."""
    try:
        _command(raw, 1)
    except ValueError:
        return False
    return True


def button_command(raw, number: int, warn: bool = False) -> str:
    """raw — настройка кнопки из config.json или None. Не key-режим или неподходящее действие -> `E<n>`."""
    if not isinstance(raw, dict) or raw.get("mode") != "key":
        return f"E{number}"
    try:
        return _command(raw, number)
    except ValueError as exc:
        if warn:
            log.warning("Кнопка %d: режим key не подходит (%s), оставляю event", number, exc)
        return f"E{number}"


def valid_pins(pins) -> bool:
    return (isinstance(pins, (list, tuple)) and len(pins) == BUTTON_COUNT
            and all(type(p) is int and p in ALLOWED_PINS for p in pins) and len(set(pins)) == BUTTON_COUNT)


def led_command(on) -> str:
    """"L1"/"L0" — индикатор нажатия (светодиод на плате) вкл/выкл."""
    return "L1" if on else "L0"


def pins_command(pins) -> str:
    """`G <8 пинов>`; при невалидных pins — команда для пинов по умолчанию."""
    return "G " + " ".join(map(str, pins if valid_pins(pins) else DEFAULT_PINS))


def preset_commands(data: dict) -> list[str]:
    """Команды для кнопок 1..8 активного пресета из сырого config.json и `S` в конце."""
    name = active(data)
    buttons = data.get("presets", {}).get(name) if name else None
    if not isinstance(buttons, dict):
        buttons = {}
    out = [button_command(buttons.get(str(n)), n, warn=True) for n in range(1, BUTTON_COUNT + 1)]
    return out + ["S"]


def handled_by_device(commands: list[str], button: int) -> bool:
    """Кнопку выполняет плата (K/C) — программа действие не выполняет."""
    return 1 <= button <= len(commands) - 1 and commands[button - 1][0] in "KC"
