"""Настройки самой программы (не кнопок): app/settings.json.

Отдельно от config.json, чтобы экспорт/импорт кнопок и пресетов не тащил за собой поведение окна.
Автозапуск здесь не хранится — его состояние живёт в реестре (system.py).
Файл локальный для компьютера, в git не попадает.
"""

import json
import logging
import os
from pathlib import Path
from typing import Any

from paths import SETTINGS_PATH

log = logging.getLogger("settings")


DEFAULTS: dict[str, Any] = {
    "close_to_tray": True,      # крестик окна — в трей, а не выход
    "notifications": True,      # уведомления в трее
    "hotkey_open": True,        # Ctrl+Alt+D — открыть окно
    "hotkey_presets": False,    # Ctrl+Alt+1…9 — пресет по порядку
    "preset_device": True,      # кнопка устройства с действием «Пресет» переключает пресеты
    "port": "",                 # COM-порт, выбранный вручную; "" — искать Pico по USB
    "confirm_stream": True,     # старт и стоп стрима — двойным нажатием кнопки
    "obs_host": "127.0.0.1",    # obs-websocket; "localhost" на Windows подключается на пару секунд дольше
    "obs_port": 4455,
    "language": "en",           # язык интерфейса: en | ru
    "obs_password": "",         # хранится открытым текстом — файл локальный
    "pins": [2, 3, 4, 5, 6, 7, 8, 9],   # GP кнопок 1..8 (если кнопки припаяны не по порядку)
    "led_indicator": True,   # светодиод на плате горит при нажатии кнопки
}


class Settings:
    def __init__(self, path: Path = SETTINGS_PATH):
        self.path = path
        self._data = {k: list(v) if isinstance(v, list) else v for k, v in DEFAULTS.items()}
        try:
            loaded = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, dict):
                self._data.update({k: v for k, v in loaded.items() if k in DEFAULTS})
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            log.warning("settings.json не прочитан (%s) — настройки по умолчанию", exc)

    def get(self, key: str) -> Any:
        return self._data[key]

    def set(self, key: str, value: Any) -> None:
        if key not in DEFAULTS:
            raise KeyError(key)
        self._data[key] = value
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as exc:
            log.error("Не удалось сохранить settings.json: %s", exc)
