"""Pont video : libVLC (callbacks RV32, thread VLC) -> QVideoFrame -> QVideoSink (VideoOutput QML).

Repris du spike prouve (mode "direct") : VLC ecrit directement dans la memoire d'un QVideoFrame mappe,
qui est pousse dans le QVideoSink depuis le thread VLC (setVideoFrame est sur entre threads).
Aucun acces QML depuis le thread VLC : seuls des signaux (livres en file au thread GUI)."""
import ctypes
import os
import time
from ctypes import CFUNCTYPE, POINTER, c_char, c_uint, c_void_p

from PySide6.QtCore import QObject, QRect, QSize, Signal, Slot
from PySide6.QtMultimedia import QVideoFrame, QVideoFrameFormat

from . import perf

LockCb = CFUNCTYPE(c_void_p, c_void_p, POINTER(c_void_p))
UnlockCb = CFUNCTYPE(None, c_void_p, c_void_p, POINTER(c_void_p))
DisplayCb = CFUNCTYPE(None, c_void_p, c_void_p)
FormatCb = CFUNCTYPE(c_uint, POINTER(c_void_p), POINTER(c_char), POINTER(c_uint), POINTER(c_uint),
                     POINTER(c_uint), POINTER(c_uint))
CleanupCb = CFUNCTYPE(None, c_void_p)

# coefficients chroma des matrices de Qt (Kr, Kg_cb, Kg_cr, Kb), limites video
YUV_K = {"bt2020": (1.6787, 0.1874, 0.6511, 2.1418), "bt709": (1.7927, 0.2132, 0.5329, 2.1124),
         "bt601": (1.5960, 0.3918, 0.8130, 2.0172)}
PIXFMT = QVideoFrameFormat.PixelFormat.Format_BGRX8888   # RV32 = B,G,R,X en memoire (repli LECTEUR_RV32=1)
# chromas 10 bits annonces par VLC (logiciel : I0AL/I0AB/P010 ; materiel : DX10 = D3D11, DXA0 = DXVA2)
TEN_BIT = {b"I0AL", b"I0AB", b"P010", b"P016", b"I2AL", b"I4AL", b"DX10", b"DXA0"}

_lib = None
GAP = float(os.environ.get("LECTEUR_SACCADE_SEUIL", "0.15"))     # trou entre deux images signale a saccades.py


def _libvlc(vlc_dir):
    global _lib
    if _lib is None:
        _lib = ctypes.CDLL(os.path.join(vlc_dir, "libvlc.dll"))
        # python-vlc declare chroma en c_char_p (non modifiable) : on redeclare
        _lib.libvlc_video_set_callbacks.argtypes = [c_void_p, LockCb, UnlockCb, DisplayCb, c_void_p]
        _lib.libvlc_video_set_callbacks.restype = None
        _lib.libvlc_video_set_format_callbacks.argtypes = [c_void_p, FormatCb, CleanupCb]
        _lib.libvlc_video_set_format_callbacks.restype = None
    return _lib


class VideoBridge(QObject):
    codedSizeChanged = Signal(int, int)

    def __init__(self, vlc_dir):
        super().__init__()
        self.lib = _libvlc(vlc_dir)
        self.sink = None
        self.closing = False
        self.fmt = None
        self.w = self.h = 0
        self.last_trim = (0.0, 0.0)
        self.frozen = False
        self.hdr = ""                    # "pq" | "hlg" : video HDR (vignette convertie en SDR)
        self.visible = None
        self.pitch = 0
        self.pixfmt = PIXFMT
        self.planes = 1
        self.matrix = ""
        self.transfer = ""
        self.src_chroma = self.out_chroma = ""
        self.source_size = None          # () -> (largeur, hauteur) de la piste video, fourni par Player
        self.pending = {}
        self.next_id = 1
        self.frames_in = 0          # images recues de VLC (display)
        self.frames_sink = 0        # images vues par le thread GUI (videoFrameChanged)
        self.errors = []
        self.last_frame_t = 0.0
        self.gaps = []              # (instant, duree) des trous entre deux images livrees
        # references vivantes, sinon le ramasse-miettes detruit les callbacks C
        self.c_lock = LockCb(self._lock)
        self.c_unlock = UnlockCb(self._unlock)
        self.c_display = DisplayCb(self._display)
        self.c_setup = FormatCb(self._setup)
        self.c_cleanup = CleanupCb(self._cleanup)

    @Slot(QObject)
    def attachSink(self, sink):
        if self.sink is sink:
            return
        self.sink = sink
        sink.videoFrameChanged.connect(self._onSinkFrame)
        if perf.ON:                                  # essais de fluidite (LECTEUR_PERF) : fenetre deja creee
            from PySide6.QtGui import QGuiApplication
            from PySide6.QtQuick import QQuickWindow
            wins = [w for w in QGuiApplication.topLevelWindows() if isinstance(w, QQuickWindow)]
            if wins:
                self._perf = perf.install(wins[0], QGuiApplication.instance(), self)

    @Slot(QVideoFrame)
    def _onSinkFrame(self, _f):
        self.frames_sink += 1

    def install(self, mp):
        p = mp._as_parameter_
        self.lib.libvlc_video_set_format_callbacks(p, self.c_setup, self.c_cleanup)
        self.lib.libvlc_video_set_callbacks(p, self.c_lock, self.c_unlock, self.c_display, None)

    def clear(self):
        """Vide l'image affichee (changement de fichier)."""
        if self.sink is not None:
            try:
                self.sink.setVideoFrame(QVideoFrame())
            except Exception:
                pass
        self.visible = None

    def snapshot(self, max_w=640):
        """Image actuelle (thread GUI) reduite, ou None."""
        if self.sink is None:
            return None
        try:
            f = self.sink.videoFrame()
            if not f.isValid():
                return None
            img = f.toImage()
            if img.isNull():
                return None
            if self.visible:
                img = img.copy(0, 0, self.visible[0], self.visible[1])
            if img.width() > max_w:
                from PySide6.QtCore import Qt
                img = img.scaledToWidth(max_w, Qt.TransformationMode.SmoothTransformation)
            fix = self.yuv_fix(chroma=False)
            if fix:                                        # meme correction P010 que l'image a l'ecran
                img = apply_yuv_fix(img, fix)
            if self.hdr:                                   # video PQ/HLG : vignette convertie comme l'image a l'ecran
                from .hdr import to_sdr
                img = to_sdr(img, self.hdr)
            img, top, bot = trim_black_bars(img, with_bars=True)
            h0 = max(1, img.height() + top + bot)
            self.last_trim = (top / h0, bot / h0)
            return img
        except Exception as e:
            self.errors.append("snapshot:" + repr(e))
            return None

    # ---- couleurs ----
    def set_color(self, matrix, transfer):
        """Matrice YUV->RGB du flux ('bt2020' | 'bt709' | 'bt601' | '') et courbe ('pq' | 'hlg' | ''), lues par
        ffmpeg. La conversion YUV->RGB est faite par Qt (GPU, virgule flottante) avec la BONNE matrice : la
        conversion RV32 de VLC appliquait BT.601 a tout (mesure : couleurs des films HD decalees)."""
        self.matrix = matrix
        self.transfer = transfer
        if self.w and self.h:
            self.fmt = self._make_fmt()

    def yuv_fix(self, chroma=True):
        """[gain, dR, dG, dB] a appliquer a la sortie RGB de Qt pour du P010 (voir Player.yuvFix), sinon [].
        chroma=False : conversion de Qt sur le processeur (toImage), dont seul le noir / blanc 8 bits est faux
        (mesure : vignette uniformement plus sombre de 2/255 que l'ecran corrige)."""
        if self.pixfmt != QVideoFrameFormat.PixelFormat.Format_P010:
            return []
        m = self.matrix or ("bt709" if self.h >= 700 else "bt601")
        kr, kgb, kgr, kb = YUV_K.get(m, YUV_K["bt709"])
        d = (128 / 255 - 32768 / 65535) if chroma else 0.0   # erreur sur le centre chroma
        y_lo = 1.16438 * (4096 / 65535 - 16 / 255)            # noir 10 bits vu par Qt
        y_hi = 1.16438 * (60160 / 65535 - 16 / 255)           # blanc 10 bits vu par Qt
        g = 1.0 / (y_hi - y_lo)
        return [g, (kr * d - y_lo) * g, (-(kgb + kgr) * d - y_lo) * g, (kb * d - y_lo) * g]

    def _make_fmt(self):
        F = QVideoFrameFormat
        f = F(QSize(self.w, self.h), self.pixfmt)
        if self.pixfmt != PIXFMT:
            m = self.matrix or ("bt709" if self.h >= 700 else "bt601")
            f.setColorSpace({"bt2020": F.ColorSpace.ColorSpace_BT2020, "bt709": F.ColorSpace.ColorSpace_BT709,
                             "bt601": F.ColorSpace.ColorSpace_BT601}.get(m, F.ColorSpace.ColorSpace_BT709))
            f.setColorRange(F.ColorRange.ColorRange_Video)
            # PQ/HLG : on laisse Qt sortir le signal code (pas d'adaptation par Qt) ; la table 3D de hdr.py
            # l'adapte ensuite en flottant (calque RGBA16F), meme courbe que la vignette et les apercus.
            f.setColorTransfer(F.ColorTransfer.ColorTransfer_BT709)
        if self.visible and self.visible != (self.w, self.h):
            f.setViewport(QRect(0, 0, self.visible[0], self.visible[1]))
        return f

    # ---- callbacks, thread VLC ----
    def _setup(self, opaque, chroma, width, height, pitches, lines):
        try:
            src = ctypes.string_at(chroma, 4)
            self.src_chroma = src.decode("ascii", "replace")
            w, h = width[0], height[0]
            # pixels non carres (ex. 595:594) : VLC propose une taille corrigee (1920x802 pour 1920x800) et
            # reechantillonne chaque image sur le processeur. On garde la taille source : l'image arrive
            # intacte, le rapport d'aspect est applique a l'affichage (player.aspect).
            src_size = self.source_size() if self.source_size else None
            if src_size and src_size != (w, h) and all(src_size):
                w, h = src_size
                width[0], height[0] = w, h
            self.w, self.h = w, h
            self.visible = None
            # sortie YUV native (aucune conversion de couleur par VLC) : 10 bits -> P010, sinon I420
            if os.environ.get("LECTEUR_RV32") == "1":
                out, self.pixfmt = b"RV32", PIXFMT
            elif src in TEN_BIT:
                out, self.pixfmt = b"P010", QVideoFrameFormat.PixelFormat.Format_P010
            else:
                out, self.pixfmt = b"I420", QVideoFrameFormat.PixelFormat.Format_YUV420P
            ctypes.memmove(chroma, out, 4)
            self.out_chroma = out.decode()
            self.fmt = self._make_fmt()
            probe = QVideoFrame(self.fmt)
            probe.map(QVideoFrame.MapMode.ReadOnly)      # bytesPerLine n'est valide qu'une fois mappe
            self.planes = probe.planeCount()
            for i in range(self.planes):
                pitches[i] = probe.bytesPerLine(i)
                lines[i] = h if i == 0 else (h + 1) // 2
            self.pitch = probe.bytesPerLine(0)
            probe.unmap()
            print(f"video: VLC {self.src_chroma} -> {self.out_chroma} {w}x{h} plans={self.planes}", flush=True)
            self.codedSizeChanged.emit(w, h)
            return 3
        except Exception as e:
            self.errors.append("setup:" + repr(e))
            return 0

    def _cleanup(self, opaque):
        self.pending.clear()

    def _lock(self, opaque, planes):
        try:
            pid = self.next_id
            self.next_id += 1
            frame = QVideoFrame(self.fmt)
            frame.map(QVideoFrame.MapMode.WriteOnly)
            cobjs = []
            for i in range(self.planes):
                cobj = ctypes.c_char.from_buffer(frame.bits(i))
                planes[i] = ctypes.addressof(cobj)
                cobjs.append(cobj)
            self.pending[pid] = (frame, cobjs)
            if perf.ON:
                perf.lock(pid)
            return pid
        except Exception as e:
            self.errors.append("lock:" + repr(e))
            return 0

    def _unlock(self, opaque, picture, planes):
        if perf.ON:
            perf.unlock(picture)

    def _display(self, opaque, picture):
        try:
            item = self.pending.pop(picture, None)
            if item is None:
                return
            frame, obj = item
            if perf.ON:
                perf.display(picture)
            del obj
            frame.unmap()
            if self.closing or self.sink is None or self.frozen:
                return          # gele : l'image affichee reste celle de la vignette de reprise
            self.frames_in += 1
            now = time.perf_counter()
            if self.last_frame_t and now - self.last_frame_t > GAP:
                self.gaps.append((now, now - self.last_frame_t))   # lu par saccades.py
                del self.gaps[:-20]
            self.last_frame_t = now
            self.sink.setVideoFrame(frame)
        except Exception as e:
            self.errors.append("display:" + repr(e))

    def crop_to_visible(self, vw, vh):
        """VLC annonce la taille CODEE (1088 pour du 1080) : on recadre par le viewport."""
        if vw and vh and self.w and self.h and vw <= self.w and vh <= self.h:
            self.visible = (vw, vh)
            self.fmt = self._make_fmt()

    def shutdown(self):
        self.closing = True


def apply_yuv_fix(img, fix):
    """rgb * gain + decalage par canal (Player.yuvFix) sur une QImage, en tables d'octets (vitesse C)."""
    from PySide6.QtGui import QImage
    img = img.convertToFormat(QImage.Format.Format_RGB32)          # octets B, G, R, X
    w, h, bpl = img.width(), img.height(), img.bytesPerLine()
    buf = bytearray(img.constBits().tobytes()[:bpl * h])
    g = fix[0]
    for ch, off in ((2, fix[1]), (1, fix[2]), (0, fix[3])):
        table = bytes(max(0, min(255, round(v * g + off * 255))) for v in range(256))
        buf[ch::4] = bytes(buf[ch::4]).translate(table)
    return QImage(bytes(buf), w, h, bpl, QImage.Format.Format_RGB32).copy()


def trim_black_bars(img, with_bars=False):
    """Retire les bandes noires incrustees dans l'image (film 2,39:1 encode en 16:9) pour la vignette Reprendre.
    Une ligne de bande est uniformement noire : aucun point n'y depasse 24/255 (une scene sombre en a toujours).
    Jamais plus d'un quart par bord ; si la limite est atteinte, c'est l'image qui est sombre : on ne coupe pas."""
    w, h = img.width(), img.height()
    if w < 16 or h < 16:
        return (img, 0, 0) if with_bars else img
    step = max(1, w // 96)

    def bar(y):
        for x in range(0, w, step):
            c = img.pixel(x, y)
            if max((c >> 16) & 255, (c >> 8) & 255, c & 255) > 24:
                return False
        return True

    lim = h // 4
    top = 0
    while top < lim and bar(top):
        top += 1
    bot = 0
    while bot < lim and bar(h - 1 - bot):
        bot += 1
    top = 0 if top >= lim else top
    bot = 0 if bot >= lim else bot
    if top < 3 and bot < 3:
        top = bot = 0
    out = img.copy(0, top, w, h - top - bot) if (top or bot) else img
    return (out, top, bot) if with_bars else out
