"""Un solo Dictador abierto: al abrirlo otra vez, se trae la ventana que ya está (con el documento que se haya pedido).

Con dos a la vez, cada uno tendría su corrector en memoria y se pisarían los ajustes y la copia de recuperación.
"""

from __future__ import annotations

import hashlib
import logging
import sys

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from dictador.config import Settings

log = logging.getLogger(__name__)

_WAIT_MS = 3000


def instance_name() -> str:
    """Uno por carpeta de ajustes (y, por tanto, por usuario de Windows)."""
    return "Dictador-" + hashlib.sha1(str(Settings.path()).lower().encode("utf-8")).hexdigest()[:16]


def hand_over(file: str = "", name: str = "") -> bool:
    """Si ya hay uno abierto, le pasa el documento y devuelve True. Si está colgado y no contesta, False: es mejor abrir
    otra ventana que no hacer nada."""
    socket = QLocalSocket()
    socket.connectToServer(name or instance_name())
    if not socket.waitForConnected(500):
        return False
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.AllowSetForegroundWindow(-1)  # Windows solo deja ponerse delante a quien se lo permite este
    socket.write(file.encode("utf-8") + b"\n")
    answered = socket.waitForBytesWritten(_WAIT_MS) and socket.waitForReadyRead(_WAIT_MS)
    socket.disconnectFromServer()
    if not answered:
        log.warning("Hay otro Dictador abierto, pero no contesta.")
    return answered


class SingleInstance(QObject):
    opened = Signal(str)  # han vuelto a abrir el programa: el documento que pedían, o vacío

    def __init__(self, parent: QObject | None = None, name: str = ""):
        super().__init__(parent)
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._connected)
        if not self._server.listen(name or instance_name()):
            log.warning("No se puede vigilar si se abre otra vez: %s", self._server.errorString())

    def close(self) -> None:
        self._server.close()

    def _connected(self) -> None:
        # Se atiende aquí mismo: el otro manda una línea nada más conectar y solo espera la respuesta.
        while (socket := self._server.nextPendingConnection()) is not None:
            while not socket.canReadLine() and socket.waitForReadyRead(1000):
                pass
            if socket.canReadLine():
                file = bytes(socket.readLine().data()).decode("utf-8", "replace").strip()
                socket.write(b"ok\n")
                socket.waitForBytesWritten(1000)
                # Con la cola de Qt: abrir un documento puede preguntar algo, y el otro está esperando.
                QTimer.singleShot(0, self, lambda file=file: self.opened.emit(file))
            socket.disconnectFromServer()
            socket.deleteLater()
