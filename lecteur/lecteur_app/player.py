"""Le lecteur : pilote libVLC depuis le thread GUI et expose son etat a QML (objet `player`)."""
import ctypes
import os
import re
import sys
import time

from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot

from . import audiosession, hdr, incrustes, jobs, langues, police, subtitles, titres, tracks
from .library import is_finished
from .video import VideoBridge

# --sub-language=none : VLC ne choisit JAMAIS seul une piste de sous-titres (sinon il prend la piste "default"
# du fichier, ex. "FR Forced", et l'incruste dans l'image en plus de notre texte). Le choix vient de _apply_defaults.
VLC_ARGS = ["--ignore-config", "--no-video-title-show", "--no-osd", "--no-sub-autodetect-file", "--no-snapshot-preview",
            "--no-media-library", "--quiet", "--no-lua", "--avcodec-hw=any", "--sub-language=none",
            # le decodeur ecrit dans sa propre memoire, pas dans le reservoir d'images de VLC : sinon, en HEVC,
            # ses fils peuvent occuper les 45 images et la video reste figee pour toujours (vidage du 10/12)
            "--no-avcodec-dr",
            # image a qui il manque une reference (H.265 WEB) : le decodeur la sort grise a 50 %, 2-3 s jusqu'a
            # l'image cle suivante (signale le 11/12). On ne montre pas les images abimees : la derniere bonne reste.
            "--no-avcodec-corrupted"]


_4K = re.compile(r"(?<![a-z0-9])(2160p|4k|uhd)(?![a-z0-9])", re.I)


def _nvidia_principale():
    """L'ecran principal est-il pilote par une carte NVIDIA ? (portable a deux cartes : Intel dessine, donc non)"""
    if os.name != "nt":
        return False

    class Dev(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_uint32), ("nom", ctypes.c_wchar * 32), ("carte", ctypes.c_wchar * 128),
                    ("etat", ctypes.c_uint32), ("id", ctypes.c_wchar * 128), ("cle", ctypes.c_wchar * 128)]
    i, d = 0, Dev(cb=ctypes.sizeof(Dev))
    try:
        while ctypes.windll.user32.EnumDisplayDevicesW(None, i, ctypes.byref(d), 0):
            if d.etat & 4:                                       # DISPLAY_DEVICE_PRIMARY_DEVICE
                return "nvidia" in d.carte.lower()
            i += 1
    except Exception:
        pass
    return False


def _dec(b):
    return b.decode("utf-8", "replace") if isinstance(b, bytes) else (b or "")


class Player(QObject):
    stateChanged = Signal()
    timeChanged = Signal()
    mediaChanged = Signal()
    tracksChanged = Signal()
    volumeChanged = Signal()
    optionsChanged = Signal()
    subtitleTextChanged = Signal()
    videoChanged = Signal()
    errorChanged = Signal()
    resumed = Signal(int)            # reprise automatique appliquee (ms)
    notice = Signal(str)             # message court pour l'OSD
    _extracted = Signal(dict)        # thread ffmpeg -> GUI
    _window_ready = Signal(dict)     # fenetre de sous-titres extraite (thread ffmpeg -> GUI)
    _probed = Signal(list)
    _hdr_found = Signal(str, str, str, str)

    def __init__(self, vlc, vlc_dir, library, settings, thumbs, mute_output=False):
        super().__init__()
        self.vlc = vlc
        self.library = library
        self.settings = settings
        self.thumbs = thumbs
        self.mute_output = mute_output
        # Essais muets : sortie audio factice. Ne JAMAIS baisser le volume a 0 pour se taire :
        # VLC regle le volume de la session Windows, que Windows memorise pour Lecteur.exe.
        police.installer()
        self.inst = vlc.Instance(*(VLC_ARGS + police.ARGS + (["--aout=dummy"] if mute_output else [])))
        self.mp = self.inst.media_player_new()
        self.bridge = VideoBridge(vlc_dir)
        self.bridge.install(self.mp)
        self.lib = self.bridge.lib
        self.bridge.source_size = self._source_size
        self.bridge.codedSizeChanged.connect(lambda *_: self.videoChanged.emit())   # format de sortie choisi
        self.media = None
        self._path = ""
        self._title = ""
        self._state = "idle"           # idle, opening, playing, paused, ended, error
        self._want = None              # (etat demande par l'utilisateur, instant) tant que VLC ne l'a pas atteint
        self._play_since = 0.0         # derniere reprise : une pause n'est pas une image figee
        self._time = 0
        self._len = 0
        self._seekable = True
        self._vol = float(settings.get("volume", 0.8))
        self._muted = bool(settings.get("muted", False))
        self._gate = False              # son coupe le temps que l'amplification > 100 % prenne (voir open)
        self._rate = 1.0
        self._loop = False
        self._audio = []
        self._audio_id = -1
        self._subs = []
        self._sub_key = "off"
        self._sub_text = ""
        self._sub_top = False
        self._sub_zones = []           # texte incruste a eviter, fige au debut de la replique (pas de saut ensuite)
        self._zone_key = None          # (debut, fin) des repliques pour lesquelles les zones ont ete decidees
        self.incrust = incrustes.Analyse()
        self._cues = None
        self._ext = []                 # sous-titres externes texte : [{path, label, detail}]
        self._embedded_spu = None      # ids VLC des pistes integrees (avant ajout de fichiers)
        self._spu_info = {}            # id VLC -> {codec, ordinal, text}
        self._extracted_files = {}     # ordinal -> srt
        self._window_files = {}        # ordinal -> fenetre d'une minute lue en attendant le fichier entier
        self._window_span = (0, 0)     # (debut, fin deja lue) de la fenetre en place
        self._window_target = None
        self._window_req = 0
        self._gap_since = None         # depuis quand notre texte ne couvre pas la position (lecture en cours)
        self._gap = False              # trou de plus de GAP_S : VLC dessine la piste en attendant (jamais rien)
        self._ff_subs = None           # codecs des flux sous-titres selon ffmpeg (ordre conteneur)
        self._pending_ass = []
        self._vw = self._vh = 0
        self._sar = 1.0
        self._fps = 0.0
        self._chapters = []
        self._error = ""
        self._scans = 0
        self._resume_to = 0
        self._last_save = 0.0
        self._t_opened = 0.0
        self.first_frame_ms = None
        self._extracted.connect(self._on_extracted)
        self._window_ready.connect(self._on_window)
        self._probed.connect(self._on_probed)
        self._hdr_lut = ""
        self._hdr_found.connect(self._on_hdr)
        self.stateChanged.connect(self._priorite)
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._poll)
        self.timer.start()

    # ------------------------------------------------------------------ proprietes
    def _priorite(self):
        """En lecture, l'appli passe un cran devant les programmes ordinaires (comme --priority=abovenormal de mpv).
        Mesure du 27/12, PC a 100 %, 4K HDR : 177 figements de plus de 60 ms en priorite normale, 26 ainsi. Gardee
        en pause (comme mpv) : l'appui qui relance doit repondre aussi vite ; les ffmpeg de fond ont leur priorite basse."""
        haute = self._state in ("opening", "playing", "paused")
        if os.name != "nt" or haute == getattr(self, "_haute", False):
            return
        self._haute = haute
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x8000 if haute else 0x20)

    @Property(bool, constant=True)
    def available(self):
        return True

    @Property(str, constant=True)
    def missingReason(self):
        return ""

    @Property(str, notify=mediaChanged)
    def source(self):
        return self._path

    @Property(str, notify=mediaChanged)
    def title(self):
        return self._title

    @Property(bool, notify=mediaChanged)
    def hasMedia(self):
        return bool(self._path)

    @Property(str, notify=stateChanged)
    def state(self):
        return self._state

    @Property(bool, notify=stateChanged)
    def playing(self):
        if self._want:
            return self._want[0] == "playing"
        return self._state in ("playing", "opening")

    @Property(int, notify=timeChanged)
    def time(self):
        return self._time

    @Property(int, notify=timeChanged)
    def duration(self):
        return self._len

    @Property(bool, notify=timeChanged)
    def seekable(self):
        return self._seekable

    @Property(float, notify=volumeChanged)
    def volume(self):
        return self._vol

    @Property(bool, notify=volumeChanged)
    def muted(self):
        return self._muted

    @Property(float, notify=optionsChanged)
    def rate(self):
        return self._rate

    @Property(bool, notify=optionsChanged)
    def loop(self):
        return self._loop

    @Property("QVariantList", notify=tracksChanged)
    def audioTracks(self):
        return self._audio

    @Property(int, notify=tracksChanged)
    def audioTrack(self):
        return self._audio_id

    @Property("QVariantList", notify=tracksChanged)
    def subtitleTracks(self):
        return self._subs

    @Property(str, notify=tracksChanged)
    def subtitleTrack(self):
        return self._sub_key

    @Property(str, notify=subtitleTextChanged)
    def subtitleText(self):
        return self._sub_text

    @Property(bool, notify=subtitleTextChanged)
    def subtitleTop(self):
        """Consigne du fichier : replique en haut ({\\an8}, style du haut, line: WebVTT)."""
        return self._sub_top

    @Property("QVariantList", notify=subtitleTextChanged)
    def subtitleZones(self):
        """Texte incruste dans l'image pendant la replique affichee : [[x0, y0, x1, y1]] en fractions de l'image.
        La vue monte la replique si l'une de ces zones recouvre la place du sous-titre au repos."""
        return self._sub_zones

    @Slot("QVariantList", float, float, float, float, result=bool)
    def zonesHit(self, zones, x0, y0, x1, y1):
        return incrustes.touche(zones, x0, y0, x1, y1)

    @Property(int, notify=videoChanged)
    def videoWidth(self):
        return self._vw

    @Property(int, notify=videoChanged)
    def videoHeight(self):
        return self._vh

    @Property(float, notify=videoChanged)
    def aspect(self):
        if self._vw and self._vh:
            return self._vw * self._sar / self._vh
        return 16 / 9

    @Property("QVariantList", notify=tracksChanged)
    def chapters(self):
        return self._chapters

    @Property(str, notify=errorChanged)
    def error(self):
        return self._error

    # ------------------------------------------------------------------ ouverture
    def _source_size(self):
        """Taille de la piste video selon le demultiplexeur (appele depuis le fil de VLC, lecture seule)."""
        try:
            for t in tracks.media_tracks(self.lib, self.mp.get_media()):
                if t["type"] == tracks.VIDEO and t.get("width") and t.get("height"):
                    return t["width"], t["height"]
        except Exception:
            pass
        return None

    def _make_media(self, path, start_ms=0):
        m = self.inst.media_new(path)
        # Decodage materiel : libvlc_video_set_callbacks force « avcodec-hw=none » sur le lecteur (VLC 3,
        # lib/media_player.c : les callbacks veulent des images en memoire). Une option du MEDIA passe devant
        # (le decodeur herite d'abord de l'entree) : d3d11va decode, VLC recopie l'image en P010 (comme le
        # « d3d11va-copy » de mpv). Mesure (_captures\fps\ab-*) : 4K HEVC 10 bits de ~3 a ~1 coeur, MAIS VLC livre
        # alors ses images moins regulierement (3 a 14 images en retard / 10 s contre 0 a 2) et, rendu sur la
        # carte Intel, 16 a 19 images sautees : logiciel par defaut. Mesure du 30/12 sur RTX 5070, PC a 100 %, 4K HDR :
        # 24 images/s sans trou, 0,9 coeur contre 3,2 et 0,5 Go de memoire contre 1,1. Donc materiel pour le 4K quand
        # une carte NVIDIA tient l'ecran. LECTEUR_DECODAGE=materiel ou logiciel : force pour un essai.
        if self._materiel(path):
            m.add_option(":avcodec-hw=any")
        if start_ms > 0:
            m.add_option(f":start-time={start_ms / 1000:.3f}")
        return m

    def _materiel(self, path):
        force = os.environ.get("LECTEUR_DECODAGE")
        if force in ("materiel", "logiciel"):
            return force == "materiel"
        if not hasattr(self, "_nvidia"):
            self._nvidia = _nvidia_principale()
        # largeur retenue a une ouverture precedente, sinon le nom du fichier : l'ouverture n'attend aucune analyse
        large = self.library.width(path)
        return self._nvidia and (large > 2560 if large else bool(_4K.search(os.path.basename(path))))

    @Slot(str)
    def open(self, path):
        self._hush(4.0)
        self.bridge.frozen = False
        if path.startswith("file:"):
            path = QUrl(path).toLocalFile()
        path = os.path.abspath(path)
        if self._path:
            self.saveProgress(snapshot=True)
        self.bridge.clear()
        self.mp.stop()
        self.thumbs.open("")          # les apercus du fichier precedent disparaissent tout de suite
        self.incrust.cancel()
        self._path = path
        self._want = None
        self.bridge.hdr = ""
        self._hdr_lut = ""
        self.bridge.set_color("", "")
        self._title = titres.titre(path)
        self._error = ""
        self._time = 0
        self._len = 0
        self._audio, self._subs, self._ext, self._chapters = [], [], [], []
        self._audio_id, self._sub_key = -1, "off"
        self._embedded_spu = None
        self._spu_info, self._extracted_files, self._ff_subs = {}, {}, None
        for f in self._window_files.values():
            self._forget(f)
        self._window_files, self._window_span, self._window_target = {}, (0, 0), None
        self._window_req += 1
        self._gap_since, self._gap = None, False
        self._pending_ass = []
        self._cues = None
        self._zone_key = None
        self._set_sub_text("", False, [])
        self._vw = self._vh = 0
        self._sar, self._fps = 1.0, 0.0
        self._scans = 0
        self._rate = 1.0
        self.first_frame_ms = None
        self._t_opened = time.perf_counter()
        self.bridge.frames_in = 0
        if not os.path.isfile(path):
            self._state = "error"
            self._error = "Fichier introuvable."
            self.mediaChanged.emit()
            self.stateChanged.emit()
            self.errorChanged.emit()
            return
        self.thumbs.open(path)
        self._resume_to = self.library.resume_position(path)
        self.library.opened(path)
        self.media = self._make_media(path, self._resume_to)
        self.mp.set_media(self.media)
        self.mp.set_rate(1.0)
        self._state = "opening"
        self._apply_volume()          # avant le 1er echantillon : jamais une fraction de seconde au mauvais volume
        # Au-dela de 100 %, VLC amplifie lui-meme, et cette amplification demandee avant le demarrage du son est
        # perdue : le debut partait a 100 % puis sautait au vrai niveau (10/12). On coupe (la coupure, elle, est
        # tenue par Windows des maintenant) jusqu'au 1er paquet de son joue, puis on reapplique et on rouvre.
        self._gate = self._vol > 1.0 and not self._muted and not self.mute_output
        if self._gate:
            self.mp.audio_set_mute(True)
        self.mp.play()
        # texte incruste dans l'image (generique, lieux) : analyse devant la lecture, des maintenant (la 1re
        # replique peut traduire un carton des la 1re seconde) ; ffmpeg en priorite la plus basse
        self.incrust.start(path, self._resume_to)
        # sous-titres voisins : texte dessine par nous, ASS confie a VLC (rendu fidele du style)
        for sp in subtitles.neighbours(path):
            if self._ass_complex(sp):
                self._pending_ass.append(sp)
            else:
                self._add_ext(sp, select=False)
        jobs.background(self._probe, path)
        self.mediaChanged.emit()
        self.stateChanged.emit()
        self.timeChanged.emit()
        self.tracksChanged.emit()
        self.errorChanged.emit()
        self.videoChanged.emit()
        self.optionsChanged.emit()

    def _probe(self, path):
        streams, dur, transfer, matrix = jobs.probe_streams(path, lambda: path == self._path)
        lut = ""
        if transfer:
            try:
                lut = hdr.lut_path(transfer)          # table 3D (calculee une fois, puis en cache)
            except Exception as e:
                print("hdr:", repr(e), file=sys.stderr)
        if path == self._path:
            self._hdr_found.emit(path, transfer, lut, matrix)
            self._probed.emit([s for s in streams if s[1] == "Subtitle"])

    @Slot(str, str, str, str)
    def _on_hdr(self, path, transfer, lut, matrix=""):
        if path != self._path:
            return
        self.bridge.set_color(matrix, transfer)
        self.bridge.hdr = transfer if lut else ""
        self._hdr_lut = QUrl.fromLocalFile(lut).toString() if lut else ""
        self.videoChanged.emit()

    @Property(str, notify=videoChanged)
    def hdrLut(self):
        """Table de conversion HDR -> SDR (url) si la video est en PQ/HLG, sinon vide."""
        return self._hdr_lut

    @Property("QVariantList", notify=videoChanged)
    def yuvFix(self):
        """Correction a ajouter apres la conversion YUV->RGB de Qt pour le P010 (video 10 bits) : Qt y applique
        les decalages des donnees 8 bits (centre chroma 128/255 au lieu de 32768/65535, noir 16/255 au lieu de
        4096/65535). Mesure : derive vert/magenta de 1 a 4/255 sans correction (tools/qualite_p010.py).
        [gain, decalage R, G, B] ; [] si rien a corriger."""
        return self.bridge.yuv_fix()

    @Slot(list)
    def _on_probed(self, subs):
        self._ff_subs = [s[3] for s in subs]
        self._map_spu()

    # ------------------------------------------------------------------ boucle d'etat
    def _watch_stall(self):
        """Filet : en lecture, plus aucune image depuis 2,5 s alors que la video en envoyait -> on relance
        le decodage a la position courante (VLC vide ses decodeurs et libere ses images)."""
        if self._state != "playing" or self.bridge.frames_in == 0 or not self.bridge.last_frame_t:
            return
        now = time.perf_counter()
        if now - max(self.bridge.last_frame_t, self._play_since) < 2.5 or now - getattr(self, "_stall_fix_t", 0) < 6:
            return
        self._stall_fix_t = now
        t = self.mp.get_time()
        print(time.strftime("%Y-%m-%d %H:%M:%S"), "image figee depuis %.1f s a %d ms : relance du decodage" % (now - self.bridge.last_frame_t, t), flush=True)
        if t > 0:
            self._hush()
            self.mp.set_time(t)

    def _hush(self, s=2.0):
        """Saut, pause, ouverture : le mouchard des figements (saccades.py) se tait quelques secondes."""
        self._quiet_until = time.perf_counter() + s

    def _poll(self):
        if not self._path or self._state == "error":
            return
        if self._gate:
            self._open_gate()
        st = str(self.mp.get_state()).split(".")[-1]
        old = self._state
        if self._want and st in ("Playing", "Paused") and old != "opening":
            st = self._settle(st)
        if st in ("Playing",):
            self._state = "playing"
        elif st == "Paused":
            self._state = "paused"
        elif st in ("Opening", "Buffering"):
            self._state = "opening" if old in ("opening", "idle") else old
        elif st == "Ended":
            self._on_end()
        elif st == "Error":
            self._state = "error"
            self._error = "Ce fichier ne peut pas être lu."
            self.errorChanged.emit()
        if self._state != old:
            if self._state == "playing":
                self._play_since = time.perf_counter()
            if self._state == "playing" and old == "opening":
                if self._want:                       # pause demandee pendant l'ouverture : le delai part d'ici
                    self._want = (self._want[0], time.perf_counter())
                # la sortie audio peut naitre apres l'etat Playing : on reapplique jusqu'a ce qu'elle existe
                self._apply_volume()
                for ms in (250, 800, 2000):
                    QTimer.singleShot(ms, self._apply_volume)
                if not self.mute_output:
                    QTimer.singleShot(400, self._check_session)
            self.stateChanged.emit()
        self._watch_stall()
        if self.first_frame_ms is None and self.bridge.frames_in > 0:
            self.first_frame_ms = round((time.perf_counter() - self._t_opened) * 1000)
        t, ln = self.mp.get_time(), self.mp.get_length()
        changed = False
        if ln > 0 and ln != self._len:
            self._len = ln
            self.library.opened(self._path, ln) if self._scans == 0 else None
            if not self.thumbs.ready:
                # au-dela du 1080p, l'apercu attend que la lecture soit installee (le decodage 4K a la priorite)
                path = self._path

                def go():
                    if self._path == path:
                        self.thumbs.start(path, ln)

                def decide():
                    heavy = self.bridge.w * self.bridge.h > 2_500_000
                    QTimer.singleShot(6500 if heavy else 0, go)
                QTimer.singleShot(1500, decide)
            changed = True
        if t >= 0 and t != self._time and self._state != "ended":
            self._time = t
            changed = True
        sk = bool(self.mp.is_seekable())
        if sk != self._seekable:
            self._seekable = sk
            changed = True
        if changed:
            self.timeChanged.emit()
        if self._resume_to and self._state == "playing" and self._time > 0:
            self.resumed.emit(self._resume_to)
            self._resume_to = 0
        # pistes : plusieurs passages (certaines apparaissent apres le demarrage)
        if self._state in ("playing", "paused") and self._len > 0:
            el = time.perf_counter() - self._t_opened
            if (self._scans == 0) or (self._scans == 1 and el > 1.5) or (self._scans == 2 and el > 4.0):
                self._scans += 1
                self._scan_tracks()
        if self._vw == 0 or self._scans:
            vw, vh = self.mp.video_get_size(0) or (0, 0)
            if vw and vh and (vw, vh) != (self._vw, self._vh):
                self._vw, self._vh = vw, vh
                self.library.set_width(self._path, vw)
                self.bridge.crop_to_visible(vw, vh)
                self.videoChanged.emit()
        self._watch_gap()
        if self._cues is not None and not self._gap:
            self._show_cues(self._time)
        if self._state in ("playing", "paused"):
            self._need_window(self._time)          # fenetre suivante avant d'arriver au bout de celle-ci
            self._enforce_spu()
        now = time.monotonic()
        if self._state == "playing" and now - self._last_save > 10:
            self._last_save = now
            self.library.update(self._path, self._time, self._len, emit=False)

    WANT_S = 3.0        # au-dela, l'etat reel de VLC reprend la main

    def _settle(self, st):
        """VLC change d'etat dans son propre fil, parfois en retard (disque lent), et ignore une demande contraire a
        l'etat qu'il croit avoir (lib/media_player.c, set_pause). L'ordre de l'utilisateur est garde et redonne
        jusqu'a ce que VLC y soit, sinon un appui sur Espace juste apres un autre se perdait."""
        want, t = self._want
        fait = (st == "Playing") == (want == "playing")
        if time.perf_counter() - t > self.WANT_S:
            self._want = None
            if not fait:
                QTimer.singleShot(0, self.stateChanged.emit)
            return st
        # meme conforme, l'ordre reste garde jusqu'au bout du delai : une pause plus ancienne peut encore arriver
        if not fait:
            self.mp.set_pause(0 if want == "playing" else 1)
        return "Playing" if want == "playing" else "Paused"

    def _ask(self, want):
        """Ordre lecture / pause : affiche aussitot, execute par VLC, verifie par _poll."""
        self._want = (want, time.perf_counter())
        if self._state != "opening":
            self.mp.set_pause(0 if want == "playing" else 1)
            self._state = want
            if want == "playing":
                self._play_since = time.perf_counter()
        self.stateChanged.emit()

    def _on_end(self):
        self._want = None
        if self._loop:
            self._hush(4.0)
            self.media = self._make_media(self._path)
            self.mp.set_media(self.media)
            self.mp.play()
            self.mp.set_rate(self._rate)
            self._state = "opening"
            self._scans = 3
            return
        if self._state != "ended":
            self._state = "ended"
            self._time = self._len
            self.library.update(self._path, self._len, self._len)
            self.timeChanged.emit()

    def _check_session(self):
        """Session Windows de l'appli restee a 0 % (memorisee par Windows pour l'exe) : on la repare."""
        if audiosession.repair(self._vol):
            self._apply_volume()

    def _open_gate(self):
        """Rouvre le son des que le 1er paquet est joue (amplification enfin acceptee), ou au bout de 3 s."""
        played = 0
        try:
            stats = self.vlc.MediaStats()
            if self.media is not None and self.media.get_stats(stats):
                played = stats.played_abuffers
        except Exception:
            pass
        if played > 0 or time.perf_counter() - self._t_opened > 3.0:
            self._gate = False
            self._apply_volume()

    def _apply_volume(self):
        v = int(round(self._vol * 100))
        self.mp.audio_set_volume(v)
        self.mp.audio_set_mute(self._muted or self._gate)

    # ------------------------------------------------------------------ pistes
    def _scan_tracks(self):
        info = {}
        try:
            for t in tracks.media_tracks(self.lib, self.mp.get_media()):
                info[t["id"]] = t
                if t["type"] == tracks.VIDEO and t.get("sar"):
                    if abs(t["sar"] - self._sar) > 1e-3 or t.get("fps", 0) != self._fps:
                        self._sar, self._fps = t["sar"], t.get("fps", 0)
                        self.videoChanged.emit()
        except Exception as e:
            print("pistes:", repr(e))
        # audio
        aud = []
        n = 0
        for tid, name in (self.mp.audio_get_track_description() or []):
            if tid < 0:
                continue
            n += 1
            t = info.get(tid, {})
            lang = langues.autonym(t.get("language"))
            title = t.get("description", "").strip()
            if title and lang and title.lower() == lang.lower():
                title = ""
            label = lang or title or self._name_from_vlc(_dec(name)) or f"Piste {n}"
            parts = [title if (title and lang) else "", langues.channels_label(t.get("channels", 0)),
                     langues.AUDIO_CODECS.get(t.get("codec", ""), "")]
            aud.append({"id": tid, "label": label, "detail": ", ".join(p for p in parts if p),
                        "code": (t.get("language") or "").lower(),
                        "raw": (t.get("description") or "") + " " + _dec(name)})
        self._audio = aud
        self._audio_id = self.mp.audio_get_track()
        # sous-titres
        spu = [(tid, _dec(name)) for tid, name in (self.mp.video_get_spu_description() or []) if tid >= 0]
        if self._embedded_spu is None:
            self._embedded_spu = {tid for tid, _ in spu}
        ordinal = 0
        self._spu_info = {}
        for tid, name in sorted(spu):
            t = info.get(tid, {})
            codec = t.get("codec", "")
            emb = tid in self._embedded_spu and codec not in ("c608", "c708")
            self._spu_info[tid] = {"codec": codec, "ordinal": ordinal if emb else None,
                                   "text": codec in langues.TEXT_SUB_FOURCC or codec == "ssa ",
                                   "kind": "ass" if codec == "ssa " else "srt", "name": name, "info": t}
            if emb:
                ordinal += 1
        self._map_spu()
        self._chapters = []
        try:
            for c in self.mp.get_full_chapter_descriptions(-1) or []:
                if c.time_offset > 0:
                    self._chapters.append(int(c.time_offset))
        except Exception:
            pass
        # selection initiale
        if self._scans == 1:
            self._apply_defaults()
            for sp in self._pending_ass:
                self.mp.add_slave(0, QUrl.fromLocalFile(sp).toString(), False)
            self._pending_ass = []
            self._start_extraction()
        self._rebuild_subs()

    # ------------------------------------------------------------------ choix par defaut
    # Regle du fondateur : version originale + sous-titres francais complets (jamais les "forces").
    _FR = re.compile(r"\b(fr|fre|fra|vf|vff|vfq|vfi|vf2|fran[cç]ais|french|truefrench)\b", re.I)
    _VO = re.compile(r"\b(vo|vost|vostfr|original|originale)\b", re.I)
    _SKIP_AUDIO = re.compile(r"comment|descri|audiodesc|\bad\b", re.I)
    _FORCED = re.compile(r"forc", re.I)
    _FULL = re.compile(r"full|complet|int[eé]gral", re.I)
    _SDH = re.compile(r"sdh|malentend|\bcc\b|\bhi\b", re.I)

    def _is_fr(self, code, text):
        return code in ("fr", "fre", "fra") or bool(self._FR.search(text or ""))

    def _apply_defaults(self):
        audio = None
        for a in self._audio:
            txt = a.get("raw", "") + " " + a["label"]
            if self._SKIP_AUDIO.search(txt):
                continue
            if self._VO.search(txt):
                audio = a
                break
            if audio is None and not self._is_fr(a.get("code", ""), txt):
                audio = a
        if audio is not None and audio["id"] != self._audio_id:
            self.selectAudio(audio["id"])
        cur = next((a for a in self._audio if a["id"] == self._audio_id), None)
        audio_fr = (cur is not None and not self._VO.search(cur.get("raw", ""))
                    and self._is_fr(cur.get("code", ""), cur.get("raw", "") + " " + cur["label"]))
        full, forced = [], []
        for tid, v in self._spu_info.items():
            t = v.get("info") or {}
            txt = (t.get("description") or "") + " " + (v.get("name") or "")
            if not self._is_fr((t.get("language") or "").lower(), txt):
                continue
            if self._FORCED.search(txt):
                forced.append(tid)
            else:
                score = (2 if self._FULL.search(txt) else 0) - (1 if self._SDH.search(txt) else 0)
                full.append((score, -tid, tid))
        ext_fr = next((i for i, e in enumerate(self._ext) if e.get("lang") == "fr"), None)
        if audio_fr:
            # film en francais : seulement les sous-titres forces (passages en langue etrangere)
            if forced:
                self._select_vlc(min(forced), quiet=True)
            else:
                self.selectSubtitle("off")
        elif full:
            self._select_vlc(max(full)[2], quiet=True)
        elif ext_fr is not None:
            self.selectSubtitle(f"ext:{ext_fr}")
        elif self._ext:
            self.selectSubtitle("ext:0")
        else:
            self.selectSubtitle("off")
        # journal (stderr = journal.txt dans l'exe) : une ligne par ouverture, pour comprendre un choix conteste
        print(f"pistes par defaut : audio {self._audio_id}, sous-titres {self._sub_key}", file=sys.stderr, flush=True)

    @staticmethod
    def _name_from_vlc(name):
        # "Piste 1 - [Français]" -> "Français"
        if "[" in name and name.endswith("]"):
            return name[name.rfind("[") + 1:-1]
        return name

    def _map_spu(self):
        """Verifie que l'ordre des pistes texte VLC correspond a celui de ffmpeg (sinon pas d'extraction)."""
        if self._ff_subs is None or not self._spu_info:
            return
        n_emb = sum(1 for v in self._spu_info.values() if v["ordinal"] is not None)
        if n_emb != len(self._ff_subs):
            for v in self._spu_info.values():
                v["ordinal"] = None
            return
        for v in self._spu_info.values():
            o = v["ordinal"]
            if o is not None and v["text"] and self._ff_subs[o] not in subtitles.TEXT_CODECS_FF | {"ass", "ssa"}:
                v["text"] = False
        self._start_extraction()

    def _text_ords(self):
        return [(v["ordinal"], v["kind"]) for v in self._spu_info.values() if v["text"] and v["ordinal"] is not None]

    def _start_extraction(self):
        if self._ff_subs is None or not self._spu_info or getattr(self, "_extract_started", None) == self._path:
            return
        ords = self._text_ords()
        if not ords:
            return
        self._extract_started = self._path
        path = self._path
        self._window_req += 1
        req = self._window_req
        start = max(0, self._time - 5000)
        self._window_target = start
        # d'abord une fenetre d'une minute autour de la position, servie au fil de sa lecture, puis le fichier
        # entier (qui la remplace)
        subtitles.extract_text_tracks(
            path, ords, lambda res: self._extracted.emit({"path": path, "files": res}),
            window=(start, self._window_cb(path, req), req, lambda: self._window_req == req))

    def _window_cb(self, path, req):
        return lambda res, a, b, final: self._window_ready.emit({"path": path, "files": res, "a": a, "b": b,
                                                                 "req": req, "final": final})

    def _need_window(self, ms):
        """Saut hors de la fenetre deja extraite, ou bout de fenetre proche, extraction complete pas encore prete :
        fenetre suivante. Une seule demande a la fois, sauf saut hors de celle qui est demandee."""
        v = self._spu_info.get(int(self._sub_key[4:])) if self._sub_key.startswith("vlc:") else None
        if not v or not v["text"] or v["ordinal"] is None or v["ordinal"] in self._extracted_files:
            return
        if getattr(self, "_extract_started", None) != self._path:
            return                      # l'extraction n'a pas commence : elle partira de la position courante
        a, b = self._window_span
        if a <= ms < b - 20000:
            return
        t = self._window_target
        if t is not None and t <= ms < t + subtitles.WINDOW_MS - 20000:
            return                      # deja demandee (ou en cours)
        start = max(0, ms - 5000)
        self._window_target = start
        path, ords = self._path, self._text_ords()
        self._window_req += 1
        req = self._window_req
        jobs.background(subtitles.extract_window, path, ords, start, self._window_cb(path, req), req,
                        lambda: self._window_req == req)

    @Slot(dict)
    def _on_window(self, d):
        """Avancee d'une fenetre (plusieurs fois par seconde pendant sa lecture), puis sa fin (final)."""
        files, final = d.get("files", {}), bool(d.get("final"))
        if d.get("path") != self._path or d.get("req") != self._window_req:
            if final:                                     # demande depassee : ffmpeg est arrete, fichiers a retirer
                for f in files.values():
                    self._forget(f)
            return
        a, b = d["a"], d["b"]
        oa, ob = self._window_span
        if self._window_files and oa <= self._time < ob and not a <= self._time < b:
            # la fenetre en place couvre la position, la nouvelle pas encore (ou jamais, en cas d'echec) : on la
            # garde, sinon la replique affichee disparaitrait le temps que la nouvelle se remplisse
            if final:
                for f in files.values():
                    if f not in self._window_files.values():
                        self._forget(f)
            return
        for f in self._window_files.values():
            if f not in files.values():
                self._forget(f)
        self._window_files = {}
        for o, f in files.items():
            if self._ass_layout(f, o):
                if final:
                    self._forget(f)
                continue
            self._window_files[o] = f
        self._window_span = (a, b)
        if final and b < a + subtitles.WINDOW_MS - subtitles.WINDOW_MARGIN and b - a > 5000:
            self._window_target = None          # lecture lente, arretee avant la fin : la suite sera redemandee
        if self._sub_key.startswith("vlc:"):
            self._select_vlc(int(self._sub_key[4:]), quiet=True, keep=True)

    @staticmethod
    def _forget(f):
        try:
            os.remove(f)
        except OSError:
            pass

    def _ass_layout(self, f, o):
        """Piste ASS mise en page (positions, karaoke) : VLC (libass) la rend fidelement, on ne la dessine pas."""
        if not f.endswith(".ass"):
            return False
        try:
            complex_ = subtitles.ass_is_complex(subtitles.read_text(f))
        except Exception:
            complex_ = True
        if complex_:
            for v in self._spu_info.values():
                if v["ordinal"] == o:
                    v["text"] = False
        return complex_

    @Slot(dict)
    def _on_extracted(self, d):
        if d.get("path") != self._path:
            return
        for o, f in d.get("files", {}).items():
            if self._ass_layout(f, o):
                continue
            self._extracted_files[o] = f
        for f in self._window_files.values():
            self._forget(f)
        self._window_files, self._window_span, self._window_target = {}, (0, 0), None
        self._window_req += 1               # une fenetre encore en lecture s'arrete et retire ses fichiers
        if self._sub_key.startswith("vlc:"):
            self._select_vlc(int(self._sub_key[4:]), quiet=True)

    def _rebuild_subs(self):
        out = [{"key": "off", "label": "Désactivés", "detail": ""}]
        n = 0
        for tid, v in sorted(self._spu_info.items()):
            n += 1
            t = v["info"]
            lang = langues.autonym(t.get("language"))
            title = (t.get("description") or "").strip()
            if title and lang and title.lower() == lang.lower():
                title = ""
            if not t:   # fichier ajoute (pas d'info de media) : nom du fichier
                label = self._name_from_vlc(v["name"])
            else:
                label = lang or title or self._name_from_vlc(v["name"]) or f"Piste {n}"
            codec = langues.SUB_CODECS.get(v["codec"], "")
            parts = langues.sub_detail(title if lang else "", codec)
            out.append({"key": f"vlc:{tid}", "label": label, "detail": ", ".join(p for p in parts if p)})
        for i, e in enumerate(self._ext):
            out.append({"key": f"ext:{i}", "label": e["label"], "detail": e["detail"]})
        self._subs = out
        self.tracksChanged.emit()

    @staticmethod
    def _ass_complex(path):
        if os.path.splitext(path)[1].lower() not in (".ass", ".ssa"):
            return False
        try:
            return subtitles.ass_is_complex(subtitles.read_text(path))
        except Exception:
            return True

    def _add_ext(self, path, select=True):
        ext = os.path.splitext(path)[1].lower()
        lang = subtitles.guess_lang(path, self._path)
        name = langues.autonym(lang) if lang else None
        label = name or os.path.splitext(os.path.basename(path))[0]
        detail = {".srt": "SRT", ".vtt": "WebVTT"}.get(ext, ext[1:].upper())
        self._ext.append({"path": path, "label": label, "detail": f"{detail}, fichier" if name else detail,
                          "lang": langues.iso1(lang) if lang else None})
        if select:
            self.selectSubtitle(f"ext:{len(self._ext) - 1}")
        else:
            self._rebuild_subs()

    GAP_S = 3.0     # s de lecture sans que notre texte couvre la position : au-dela, VLC dessine la piste

    def _ours(self):
        """Infos de la piste choisie si c'est une piste texte que NOUS dessinons, sinon None."""
        if not self._sub_key.startswith("vlc:"):
            return None
        v = self._spu_info.get(int(self._sub_key[4:]))
        return v if v and v["text"] and v["ordinal"] is not None else None

    def _covered(self):
        """Notre texte sait-il quoi afficher a la position courante ? (fichier entier lu, ou fenetre qui la contient)"""
        v = self._ours()
        if v is None:
            return True
        if self._cues is None:
            return False
        if v["ordinal"] in self._extracted_files:
            return True
        a, b = self._window_span
        return a <= self._time < b

    def _watch_gap(self):
        """Filet (25/12, 3 minutes sans sous-titres sur un gros fichier) : si notre texte ne couvre pas la position
        pendant plus de GAP_S de lecture (disque lent, ffmpeg en echec), VLC dessine la piste en attendant, avec sa
        police. Des que notre texte couvre, il reprend la main."""
        if self._covered():
            if self._gap:
                self._gap = False
                self._zone_key = None
            self._gap_since = None
        elif self._state == "playing":
            now = time.monotonic()
            if self._gap_since is None:
                self._gap_since = now
            elif not self._gap and now - self._gap_since > self.GAP_S:
                self._gap = True
                self._set_sub_text("", False, [])
        else:
            self._gap_since = None              # en pause : le delai repart de zero a la reprise

    def _wanted_spu(self):
        """Piste que VLC doit incruster : celle choisie quand NOTRE texte ne peut pas la dessiner (sous-titres
        image, ASS mis en page). Une piste texte n'est pas confiee a VLC le temps de l'extraction (sa police
        s'affichait au demarrage), sauf trou de plus de GAP_S (voir _watch_gap)."""
        if not self._sub_key.startswith("vlc:"):
            return -1
        tid = int(self._sub_key[4:])
        if self._ours() is not None:
            return tid if self._gap else -1
        return tid if self._cues is None else -1

    def _enforce_spu(self):
        """Une seule source : si VLC incruste autre chose que la piste voulue (nouveau media apres boucle ou
        redemarrage, reselection interne), on le remet d'aplomb."""
        want = self._wanted_spu()
        if self.mp.video_get_spu() != want and (want == -1 or want in self._spu_info):
            self.mp.video_set_spu(want)

    def _set_sub_text(self, txt, top, zones=None):
        zones = self._sub_zones if zones is None else zones
        if txt != self._sub_text or top != self._sub_top or zones != self._sub_zones:
            self._sub_text, self._sub_top, self._sub_zones = txt, top, zones
            self.subtitleTextChanged.emit()

    def _show_cues(self, ms):
        """Replique(s) a l'instant ms. Le texte incruste a eviter est decide au DEBUT de la replique puis fige :
        un resultat d'analyse arrive pendant qu'elle est affichee ne servira qu'a la suivante (jamais de saut).
        Une consigne du fichier (haut ou bas impose) passe avant."""
        txt, pos, a, b = self._cues.at(ms)
        if not txt:
            self._zone_key = None
            self._set_sub_text("", False, [])
            return
        zones = self._sub_zones
        if (a, b) != self._zone_key:
            new = [] if pos else self.incrust.zones(a, b)
            if self._zone_key and self._zone_key[0] <= ms < self._zone_key[1]:
                # une replique arrive pendant qu'une autre est encore affichee : on ne retire rien (un saut en
                # arriere, lui, repart de zero)
                new = new + [z for z in self._sub_zones if z not in new]
            zones, self._zone_key = new, (a, b)
        self._set_sub_text(txt, pos == "top", zones)

    def _select_vlc(self, tid, quiet=False, keep=False):
        """keep : simple rechargement des repliques de la piste deja choisie (avancee d'une fenetre) : la replique
        affichee garde sa place, et le filet (_gap) reste juge par _watch_gap."""
        v = self._spu_info.get(tid)
        srt = None
        ours = bool(v and v["text"] and v["ordinal"] is not None)        # piste texte : dessinee par nous
        if ours:
            srt = self._extracted_files.get(v["ordinal"]) or self._window_files.get(v["ordinal"])
        if not keep:
            self._gap_since, self._gap = None, False
        if srt:
            try:
                self._cues = subtitles.Cues(subtitles.load(srt))
            except Exception:
                self._cues = None
        else:
            self._cues = None
        self._sub_key = f"vlc:{tid}"
        if self._cues is None:
            self._set_sub_text("", False, [])
        if not keep:
            self._zone_key = None
        self._watch_gap()
        self.mp.video_set_spu(self._wanted_spu())
        if self._cues is not None and not self._gap:
            self._show_cues(self._time)
        if not quiet:
            self.tracksChanged.emit()

    @Slot(str)
    def selectSubtitle(self, key):
        self._zone_key = None
        if key == "off":
            self._cues = None
            self._set_sub_text("", False, [])
            self.mp.video_set_spu(-1)
            self._sub_key = "off"
        elif key.startswith("vlc:"):
            self._select_vlc(int(key[4:]), quiet=True)
        elif key.startswith("ext:"):
            i = int(key[4:])
            if 0 <= i < len(self._ext):
                try:
                    self._cues = subtitles.Cues(subtitles.load(self._ext[i]["path"]))
                except Exception:
                    self._cues = None
                    self._set_sub_text("", False, [])
                    self.notice.emit("Sous-titres illisibles")
                    return
                self.mp.video_set_spu(-1)
                self._sub_key = key
                self._show_cues(self._time)
        self._rebuild_subs()

    @Slot(str)
    def addSubtitle(self, path):
        if path.startswith("file:"):
            path = QUrl(path).toLocalFile()
        if self._ass_complex(path):
            before = {tid for tid, _ in (self.mp.video_get_spu_description() or [])}
            self.mp.add_slave(0, QUrl.fromLocalFile(path).toString(), True)

            def later(tries=[0]):
                now = {tid for tid, _ in (self.mp.video_get_spu_description() or [])}
                new = sorted(now - before)
                if new:
                    self._scan_tracks()
                    self._select_vlc(new[-1])
                    self._rebuild_subs()
                elif tries[0] < 20:
                    tries[0] += 1
                    QTimer.singleShot(150, later)
            QTimer.singleShot(150, later)
        else:
            self._add_ext(path, select=True)

    @Slot(int)
    def selectAudio(self, tid):
        if self.mp.audio_set_track(tid) == 0:
            self._audio_id = tid
            self.tracksChanged.emit()

    # ------------------------------------------------------------------ commandes
    @Slot()
    def togglePause(self):
        self._hush()
        if self._state == "ended":
            self.restart()
        elif self._state == "opening":
            self._ask("paused" if self.playing else "playing")
        elif self._state == "playing":
            self._ask("paused")
            # position gardee, sans refaire l'accueil (cache derriere) : il se met a jour quand on y revient
            self.library.update(self._path, self._time, self._len, emit=False)
        elif self._state == "paused":
            self.bridge.frozen = False
            self._ask("playing")

    @Slot(bool)
    def freezeVideo(self, on):
        """Fige l'image affichee (sortie vers l'accueil) : VLC peut encore livrer une ou deux images apres la
        pause ; la vignette et l'image qui se pose dessus doivent etre la meme."""
        self.bridge.frozen = bool(on)

    @Slot()
    def play(self):
        if self._state in ("paused", "ended") or (self._state == "opening" and not self.playing):
            self.togglePause()

    @Slot()
    def pause(self):
        if self._state == "playing" or (self._state == "opening" and self.playing):
            self.togglePause()

    @Slot()
    def restart(self):
        if not self._path:
            return
        if self._state == "ended":
            self._want = None
            self.media = self._make_media(self._path)
            self.mp.set_media(self.media)
            self.mp.play()
            self.mp.set_rate(self._rate)
            self._state = "opening"
            self._scans = 3
            self._time = 0
            self.stateChanged.emit()
            self.timeChanged.emit()
            return
        self.seek(0)
        if self._state == "paused":
            self.togglePause()

    @Slot(float)
    def seek(self, ms):
        if not self._path or self._len <= 0:
            return
        ms = int(max(0, min(self._len - 250, ms)))
        self._hush()
        if self._state == "ended":
            self.media = self._make_media(self._path, ms)
            self.mp.set_media(self.media)
            self.mp.play()
            self._state = "opening"
            self._scans = 3
            self.stateChanged.emit()
        else:
            self.mp.set_time(ms)
        self._time = ms
        self.timeChanged.emit()
        self.incrust.focus(ms)
        self._need_window(ms)
        if self._cues is not None and not self._gap:
            self._show_cues(ms)

    @Slot(float)
    def seekBy(self, delta):
        self.seek(self._time + delta)

    @Slot(float)
    def setVolume(self, v):
        v = max(0.0, min(2.0, round(v * 100) / 100))      # jusqu'a 200 %, comme VLC (09/12)
        self._vol = v
        if self._muted and v > 0:
            self._muted = False
        self._gate = False
        self._apply_volume()
        self.settings.set("volume", v)
        self.settings.set("muted", self._muted)
        self.volumeChanged.emit()

    @Slot()
    def toggleMute(self):
        self._muted = not self._muted
        self._gate = False
        self._apply_volume()
        self.settings.set("muted", self._muted)
        self.volumeChanged.emit()

    @Slot(float)
    def setRate(self, r):
        self._rate = r
        self.mp.set_rate(r)
        self.optionsChanged.emit()

    @Slot(bool)
    def setLoop(self, on):
        self._loop = on
        self.optionsChanged.emit()

    # ------------------------------------------------------------------ sauvegarde
    @Slot(bool)
    def saveProgress(self, snapshot=True, wait=False):
        if not self._path or self._state == "error":
            return
        if os.environ.get("LECTEUR_STATS"):          # essais : images decodees / affichees / perdues
            try:
                import json
                with open(os.environ["LECTEUR_STATS"], "w", encoding="utf-8") as f:
                    json.dump({"vlc": self.stats(), "recues": self.bridge.frames_in, "vues": self.bridge.frames_sink,
                               "position": self._time, "sortie": [self.bridge.w, self.bridge.h]}, f)
            except Exception:
                pass
        thumb = None
        if snapshot and not is_finished(self._time, self._len):
            img = self.bridge.snapshot(1600)     # sert aussi de grande image « Reprendre » sur l'accueil
            if img is not None:
                thumb = self.library.thumb_path(self._path)
                if not img.save(thumb, "JPG", 85):
                    thumb = None
        self.library.update(self._path, self._time, self._len, thumb=thumb, wait=wait,
                            trim=self.bridge.last_trim if thumb else None)

    def stats(self):
        s = self.vlc.MediaStats()
        m = self.mp.get_media()
        if m is not None and m.get_stats(s):
            return {"decoded_video": s.decoded_video, "displayed": s.displayed_pictures, "lost": s.lost_pictures,
                    "audio_played": s.played_abuffers, "audio_lost": s.lost_abuffers,
                    "audio_decoded": s.decoded_audio, "read_bytes": s.read_bytes, "demux_bytes": s.demux_read_bytes,
                    "corrupted": s.demux_corrupted, "discontinuity": s.demux_discontinuity}
        return {}

    def shutdown(self):
        try:
            self.saveProgress(snapshot=True, wait=True)
        except Exception:
            pass
        self.library.flush()                # ecritures deposees et pas encore faites, rien de plus
        self.settings.flush()
        self.timer.stop()
        self.thumbs.cancel()
        self.incrust.cancel()
        self.bridge.shutdown()
        self.mp.stop()
        self.mp.release()
        self.inst.release()
