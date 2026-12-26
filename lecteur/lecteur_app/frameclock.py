"""Heure de la derniere image presentee a l'ecran, sans jamais faire attendre le fil de dessin.

Le signal frameSwapped part du fil de dessin de Qt. Un appel Python direct depuis ce fil lui fait attendre le
verrou de Python. Si le fil de l'interface tient ce verrou pendant qu'il attend lui-meme le fil de dessin
(fermeture ou reduction de la fenetre demandee par un bouton de l'appli), les deux s'attendent pour toujours :
l'appli reste en memoire sans fenetre, et le guet, qui a besoin du meme verrou, ne peut pas l'arreter (25/12 :
deux copies bloquees dans la fermeture, chaque ouverture suivante les attendait 1,5 s pour rien).
Ici le signal est remis en file a un petit fil a part : le fil de dessin ne fait que deposer un message."""
import atexit
import time

from PySide6.QtCore import QObject, Qt, QThread, Slot


class FrameClock(QObject):
    def __init__(self):
        super().__init__()
        self.mono = time.monotonic()
        self.perf = time.perf_counter()

    @Slot()
    def swapped(self):
        self.mono = time.monotonic()
        self.perf = time.perf_counter()


_clocks = {}


def attach(view):
    """Horloge des images de cette vue (une seule par vue) : attributs mono et perf, lus depuis n'importe quel fil."""
    c = _clocks.get(id(view))
    if c is None:
        th = QThread()
        th.setObjectName("images")
        c = FrameClock()
        c._thread = th
        c._view = view                 # garde la vue en vie : son identifiant reste unique
        c.moveToThread(th)
        th.start()
        view.frameSwapped.connect(c.swapped, Qt.ConnectionType.QueuedConnection)
        _clocks[id(view)] = c
    return c


def stop():
    for c in list(_clocks.values()):
        c._thread.quit()
        c._thread.wait(1000)
    _clocks.clear()


# sortie normale de Python (essais sans ecran) : un fil Qt encore en marche a sa destruction arrete le programme
# brutalement. L'appli en fenetre, elle, s'arrete d'un coup (hard_exit) et ne passe pas par ici.
atexit.register(stop)
