"""Один экземпляр программы.

Mutex Windows отвечает на вопрос «уже запущено?» (второй экземпляр всё равно не смог бы
открыть COM-порт). Если уже запущено — новый процесс через локальный канал (QLocalSocket)
просит старый показать окно и сразу выходит.
"""

import ctypes
import logging

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

log = logging.getLogger("gui")

MUTEX_NAME = "Local\\DIYStreamDeck"
SERVER_NAME = "DIYStreamDeck-show"
ERROR_ALREADY_EXISTS = 183

_mutex = None   # держим ссылку, пока жив процесс


def acquire() -> bool:
    """True — мы первые; False — программа уже запущена."""
    global _mutex
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    return ctypes.get_last_error() != ERROR_ALREADY_EXISTS


def release() -> None:
    """Отпустить mutex (программа не смогла запуститься — не мешать следующему запуску)."""
    global _mutex
    if _mutex:
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle(_mutex)
        except Exception:
            pass
    _mutex = None


def ask_running_to_show(timeout_ms: int = 1000) -> bool:
    """Попросить уже запущенный экземпляр показать окно. False — он не ответил."""
    socket = QLocalSocket()
    socket.connectToServer(SERVER_NAME)
    if not socket.waitForConnected(timeout_ms):
        return False
    socket.write(b"show\n")
    ok = socket.waitForBytesWritten(timeout_ms)
    socket.disconnectFromServer()
    return ok


class ShowRequestServer(QObject):
    """Слушает просьбы «покажи окно» от повторных запусков."""

    show_requested = Signal()

    def __init__(self):
        super().__init__()
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_connection)
        QLocalServer.removeServer(SERVER_NAME)   # хвост от упавшего процесса
        if not self._server.listen(SERVER_NAME):
            log.warning("Не удалось открыть канал %s: %s", SERVER_NAME, self._server.errorString())

    def _on_connection(self) -> None:
        while self._server.hasPendingConnections():
            conn = self._server.nextPendingConnection()
            conn.readyRead.connect(lambda c=conn: self._on_ready_read(c))
            conn.disconnected.connect(conn.deleteLater)

    def _on_ready_read(self, conn: QLocalSocket) -> None:
        if b"show" in bytes(conn.readAll()):
            self.show_requested.emit()
