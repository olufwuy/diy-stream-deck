"""Самопроверка: при preset_device=False кнопка устройства с действием «Пресет» не переключает пресет.

Запуск: py app/test_preset_ways.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from actions import ActionRunner  # noqa: E402
from config import parse_config  # noqa: E402
from settings import DEFAULTS  # noqa: E402

assert DEFAULTS["preset_device"] is True


class Store:
    error = None

    def __init__(self):
        self._c = parse_config({"presets": {"p": {"1": {"action": "preset", "preset": "next"}}}})

    def get(self):
        return self._c


calls: list[str] = []
for enabled, expected in ((True, ["next"]), (False, [])):
    calls.clear()
    ActionRunner(Store(), None, None, None, switch_preset=calls.append,
                 preset_device=lambda: enabled).handle(1, True)
    assert calls == expected, (enabled, calls)
# «Выполнить сейчас» из программы переключает и при выключенном preset_device
calls.clear()
ActionRunner(Store(), None, None, None, switch_preset=calls.append,
             preset_device=lambda: False).handle(1, True, from_device=False)
assert calls == ["next"], calls
print("test_preset_ways: OK")
