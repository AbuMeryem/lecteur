"""Remplacant du lecteur quand VLC est absent : l'interface affiche le message « VLC est nécessaire »."""
from PySide6.QtCore import QObject, Property, Signal, Slot


class NoBridge(QObject):
    @Slot(QObject)
    def attachSink(self, sink):
        pass


class NoPlayer(QObject):
    stateChanged = Signal()
    timeChanged = Signal()
    mediaChanged = Signal()
    resumed = Signal(int)
    notice = Signal(str)

    def __init__(self, reason):
        super().__init__()
        self._reason = reason or "absent"

    def _c(t, v):  # noqa
        return Property(t, lambda self: v, constant=True)

    available = _c(bool, False)
    hasMedia = _c(bool, False)
    source = _c(str, "")
    title = _c(str, "")
    state = _c(str, "idle")
    playing = _c(bool, False)
    time = _c(int, 0)
    duration = _c(int, 0)
    seekable = _c(bool, False)
    volume = _c(float, 0.8)
    muted = _c(bool, False)
    rate = _c(float, 1.0)
    loop = _c(bool, False)
    audioTracks = _c("QVariantList", [])
    audioTrack = _c(int, -1)
    subtitleTracks = _c("QVariantList", [])
    subtitleTrack = _c(str, "off")
    subtitleText = _c(str, "")
    subtitleTop = _c(bool, False)
    subtitleZones = _c("QVariantList", [])
    videoWidth = _c(int, 0)
    videoHeight = _c(int, 0)
    aspect = _c(float, 16 / 9)
    chapters = _c("QVariantList", [])
    error = _c(str, "")
    hdrLut = _c(str, "")

    @Property(str, constant=True)
    def missingReason(self):
        return self._reason

    def shutdown(self):
        pass

    for _n, _t in (("open", (str,)), ("selectSubtitle", (str,)), ("addSubtitle", (str,)), ("togglePause", ()),
                   ("play", ()), ("pause", ()), ("restart", ()), ("toggleMute", ()), ("seek", (float,)),
                   ("seekBy", (float,)), ("setVolume", (float,)), ("setRate", (float,)), ("selectAudio", (int,)),
                   ("setLoop", (bool,)), ("saveProgress", (bool,)), ("freezeVideo", (bool,))):
        locals()[_n] = Slot(*_t, name=_n)(lambda self, *a: None)
    del _n, _t
