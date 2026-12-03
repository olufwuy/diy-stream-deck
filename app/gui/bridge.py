"""Мост между ядром и интерфейсом.

DeviceReader и ConfigStore вызывают колбэки из своих фоновых потоков, а трогать
виджеты можно только из главного потока Qt. Поэтому колбэки ядра просто испускают
сигналы — Qt сам доставит их в главный поток (queued connection).
"""

from typing import Optional

from PySide6.QtCore import QObject, Signal


class CoreBridge(QObject):
    button_event = Signal(int, bool)     # кнопка 1..8, True — нажата
    device_status = Signal(object)       # имя COM-порта или None — нет связи
    config_changed = Signal()            # config.json перечитан (успешно или с ошибкой)
    mic_changed = Signal(bool)           # кнопка переключила микрофон: True — выключен
    notify = Signal(str, str)            # уведомление в трее из фонового потока: заголовок, текст

    def __init__(self):
        super().__init__()
        self.port: Optional[str] = None   # последний известный порт, читать из главного потока
        self.device_status.connect(self._remember_port)

    def _remember_port(self, port: Optional[str]) -> None:
        self.port = port
