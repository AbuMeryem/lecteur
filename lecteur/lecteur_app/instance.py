"""Instance unique : un 2e lancement envoie son fichier a la fenetre deja ouverte, puis se ferme."""
import ctypes
import getpass
import json
import os

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


def server_name():
    try:
        user = getpass.getuser()
    except Exception:
        user = "x"
    suffix = os.environ.get("LECTEUR_INSTANCE", "")  # essais : instance separee de celle du fondateur
    return "Lecteur-instance-" + "".join(c for c in user if c.isalnum()) + suffix


def send_to_running(files, timeout_ms=800):
    """Renvoie True si une instance a recu la demande (le processus courant doit alors se fermer)."""
    s = QLocalSocket()
    s.connectToServer(server_name())
    if not s.waitForConnected(timeout_ms):
        return False
    try:
        ctypes.windll.user32.AllowSetForegroundWindow(-1)   # ASFW_ANY : la fenetre ouverte peut passer devant
    except Exception:
        pass
    s.write(json.dumps({"open": [os.path.abspath(f) for f in files]}).encode("utf-8") + b"\n")
    s.flush()
    s.waitForBytesWritten(timeout_ms)
    s.disconnectFromServer()
    return True


class InstanceServer(QObject):
    openRequested = Signal(list)

    def __init__(self):
        super().__init__()
        self.server = QLocalServer()
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        name = server_name()
        if not self.server.listen(name):
            QLocalServer.removeServer(name)
            self.server.listen(name)
        self.server.newConnection.connect(self._accept)

    def _accept(self):
        while self.server.hasPendingConnections():
            c = self.server.nextPendingConnection()
            buf = bytearray()

            def read(c=c, buf=buf):
                buf.extend(bytes(c.readAll()))
                if b"\n" in buf:
                    try:
                        msg = json.loads(bytes(buf).split(b"\n")[0].decode("utf-8"))
                        self.openRequested.emit(list(msg.get("open", [])))
                    except Exception:
                        pass
                    c.disconnectFromServer()
            c.readyRead.connect(read)
            c.disconnected.connect(c.deleteLater)
