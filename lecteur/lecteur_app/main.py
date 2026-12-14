"""Point d'entree de Lecteur."""
import argparse
import os
import sys

from . import paths


# fichiers de son seuls : ils se lisent en arriere-plan (fenetre reduite, sans prendre la main ; 11/12)
AUDIO_EXT = {".mp3", ".flac", ".m4a", ".wav", ".ogg", ".oga", ".opus", ".aac", ".wma", ".aiff", ".aif",
             ".ape", ".alac", ".mka", ".ac3", ".dts", ".mpc", ".wv"}


def is_audio(path):
    return os.path.splitext(path or "")[1].lower() in AUDIO_EXT


def parse_args(argv):
    ap = argparse.ArgumentParser(prog="WatchTheHeck", add_help=True)
    ap.add_argument("fichier", nargs="?", help="video a ouvrir")
    ap.add_argument("--cadre-natif", action="store_true", help="barre de titre Windows (sombre) au lieu du cadre integre")
    ap.add_argument("--selftest", metavar="DOSSIER", help="scenario de test sans ecran (QT_QPA_PLATFORM=offscreen)")
    ap.add_argument("--scenario", default="complet")
    ap.add_argument("--taille", default="1440x810")
    ap.add_argument("--dpr", type=float, default=1.0)
    ap.add_argument("--media", action="append", default=[])
    return ap.parse_args(argv)


def load_fonts():
    from PySide6.QtGui import QFontDatabase
    fams = set()
    for f in ("InstrumentSans-VF.ttf", "InstrumentSans-Italic-VF.ttf", "Inter-VF.ttf", "MonaSans-VF.ttf"):
        fid = QFontDatabase.addApplicationFont(os.path.join(paths.FONTS, f))
        if fid >= 0:
            fams.update(QFontDatabase.applicationFontFamilies(fid))
    return fams


def build_context(headless):
    """Cree les objets exposes a QML. Renvoie un dict."""
    from .library import Library, Settings
    from .sysprefs import SysPrefs
    from .thumbs import Thumbs
    from . import vlcfind
    settings = Settings()
    library = Library()
    thumbs = Thumbs()
    prefs = SysPrefs()
    vlc, info = vlcfind.load()
    if vlc is None:
        from .noplayer import NoBridge, NoPlayer
        player, bridge = NoPlayer(info), NoBridge()
    else:
        from .player import Player
        # essais : sortie audio factice, sauf LECTEUR_SON_REEL=1 (essais de la session Windows, avec "muted" dans les reglages)
        mute = (headless and os.environ.get("LECTEUR_SON_REEL") != "1") or os.environ.get("LECTEUR_MUET") == "1"
        player = Player(vlc, info, library, settings, thumbs, mute_output=mute)
        bridge = player.bridge
    from .medialib import MediaLib
    medialib = MediaLib(settings, library)
    return {"settings": settings, "library": library, "thumbs": thumbs, "prefs": prefs, "player": player,
            "videoBridge": bridge, "medialib": medialib}


def setup_engine(engine, ctx, fenetre):
    engine.addImportPath(paths.QML_DIR)
    rc = engine.rootContext()
    for k in ("player", "videoBridge", "library", "thumbs", "prefs", "medialib"):
        rc.setContextProperty(k, ctx[k])
    rc.setContextProperty("fenetre", fenetre)


def call(root, name, *args):
    from PySide6.QtCore import QMetaObject, Q_ARG
    QMetaObject.invokeMethod(root, name, *[Q_ARG("QVariant", a) for a in args])


def _frame_meter(view, app):
    """Essais uniquement (LECTEUR_MESURE_IMAGES=<fichier>) : instant de chaque image presentee (frameSwapped,
    fil de rendu, horloge murale en ns) ecrit toutes les 250 ms, pour mesurer les intervalles entre images
    pendant les animations. L'appli peut etre arretee net (bureau d'essai) : rien n'attend la fermeture."""
    path = os.environ.get("LECTEUR_MESURE_IMAGES")
    if not path:
        return None
    import time
    from PySide6.QtCore import Qt as _Qt, QTimer
    buf = []
    out = open(path, "a", encoding="ascii", buffering=1)

    def on_swap():
        buf.append(time.time_ns())

    def flush():
        if buf:
            chunk = buf[:]
            del buf[:len(chunk)]
            out.write("\n".join(str(t) for t in chunk) + "\n")
    view.frameSwapped.connect(on_swap, _Qt.ConnectionType.DirectConnection)
    t = QTimer(app)
    t.setInterval(250)
    t.timeout.connect(flush)
    t.start()
    return t


def hard_exit(code=0):
    """Arret immediat du processus, comme « Fin de tache ». os._exit passe par ExitProcess, qui reveille
    chaque DLL (VLC, Direct3D, pilotes) : si l'une est bloquee, le processus reste en memoire pour toujours
    (vu le 10/12 : 0,2 Mo, sans fenetre, interceptant les fichiers ouverts ensuite). TerminateProcess non."""
    try:
        sys.stdout.flush(); sys.stderr.flush()
    except Exception:
        pass
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.TerminateProcess(ctypes.c_void_p(k.GetCurrentProcess()), int(code) & 0xFFFFFFFF)
    os._exit(code)


def watch_hangs(app, view=None):
    """Si l'interface se fige plus de 5 s, ecrit dans le journal ou chaque fil est bloque (une fois par blocage)."""
    import faulthandler, threading, time
    from PySide6.QtCore import QTimer
    beat = [time.monotonic()]
    t = QTimer(app)
    t.setInterval(500)
    t.timeout.connect(lambda: beat.__setitem__(0, time.monotonic()))
    t.start()
    app._hang_timer = t
    # fil de dessin : heure de la derniere image affichee (emis depuis ce fil, connexion directe)
    drawn = [time.monotonic()]
    if view is not None:
        from PySide6.QtCore import Qt as _Qt
        view.frameSwapped.connect(lambda: drawn.__setitem__(0, time.monotonic()), _Qt.ConnectionType.DirectConnection)
        view.sceneGraphError.connect(lambda e, m: print(time.strftime("%Y-%m-%d %H:%M:%S"), "erreur de rendu :", e, m, flush=True))

    def watch():
        dumped = False
        while True:
            time.sleep(1)
            late = time.monotonic() - beat[0]
            if late > 5 and not dumped:
                dumped = True
                try:
                    print(time.strftime("%Y-%m-%d %H:%M:%S"), "interface figee depuis %.0f s, piles des fils :" % late, flush=True)
                    faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
                    sys.stderr.flush()
                except Exception:
                    pass
            # interface ET dessin figes 8 s (fil de dessin bloque, fermeture qui l'attend) :
            # le processus resterait sans fenetre dans le Gestionnaire des taches -> arret d'office
            if late > 8 and time.monotonic() - drawn[0] > 8:
                try:
                    print(time.strftime("%Y-%m-%d %H:%M:%S"), "interface et rendu figes : arret d'office", flush=True)
                    faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
                    sys.stderr.flush()
                finally:
                    hard_exit(3)
            elif late < 2 and dumped:
                dumped = False
                print(time.strftime("%Y-%m-%d %H:%M:%S"), "interface de nouveau active", flush=True)
    threading.Thread(target=watch, daemon=True, name="guet").start()


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    headless = bool(args.selftest)
    if headless:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("QT_QUICK_BACKEND", "rhi")
        os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
        base = os.path.abspath(args.selftest)
        os.environ.setdefault("LECTEUR_DATA", os.path.join(base, "_donnees"))
        os.environ.setdefault("LECTEUR_CACHE", os.path.join(base, "_cache"))
        os.environ.setdefault("LECTEUR_TAILLE_LIBRE", "1")
    from PySide6.QtCore import QCoreApplication, Qt, qInstallMessageHandler
    from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon

    # messages Qt / QML dans le journal (l'exe n'a pas de console) : avertissements visibles et datables
    def qt_message(mode, ctx, msg):
        try:
            print(f"[qt] {msg}", file=sys.stderr, flush=True)
        except Exception:
            pass
    qInstallMessageHandler(qt_message)
    QCoreApplication.setOrganizationName("Lecteur")
    QCoreApplication.setApplicationName("Lecteur")
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QGuiApplication(sys.argv[:1])
    app.setApplicationDisplayName("WatchTheHeck")

    files = [args.fichier] if args.fichier else []
    if not headless:
        from .instance import InstanceServer, send_to_running
        if send_to_running(files):
            return 0
        server = InstanceServer()

    fams = load_fonts()
    f = QFont("Instrument Sans" if "Instrument Sans" in fams else (sorted(fams)[0] if fams else "Segoe UI"))
    f.setPixelSize(15)
    app.setFont(f)
    icon = os.path.join(paths.ASSETS, "lecteur.ico")
    if os.path.isfile(icon):
        app.setWindowIcon(QIcon(icon))
    if not headless:
        from .raccourcis import refresh_shortcut_icons
        refresh_shortcut_icons()            # nouvelle icone apres mise a jour : raccourcis relus par Windows

    ctx = build_context(headless)
    qml = os.path.join(paths.QML_DIR, "Main.qml")

    if headless:
        from .winframe import WindowControl
        from .headless import HeadlessHost
        from . import selftest
        w, h = (int(v) for v in args.taille.lower().split("x"))
        host = HeadlessHost(w, h, args.dpr)
        fen = WindowControl(None)
        setup_engine(host.engine, ctx, fen)
        qInstallMessageHandler(None)            # chargement : voir plus bas (view.setSource)
        root = host.load(qml)
        qInstallMessageHandler(qt_message)
        test = selftest.Runner(app, host, root, ctx, fen, args)
        app.aboutToQuit.connect(ctx["player"].shutdown)
        test.start()
        code = app.exec()
        # l'interface d'abord, les objets Python ensuite (sinon chaque liaison QML signale un objet nul a la fermeture)
        import shiboken6
        host.timer.stop()
        shiboken6.delete(host.root)
        shiboken6.delete(host.engine)
        return code

    from PySide6.QtCore import QRect
    from PySide6.QtQuick import QQuickView
    from .winframe import FramelessView, WindowControl
    view = FramelessView(native_frame=args.cadre_natif)
    view.setColor(QColor("#020201"))
    view.setTitle("WatchTheHeck")
    view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    fen = WindowControl(view)
    setup_engine(view.engine(), ctx, fen)
    from PySide6.QtCore import QUrl
    # pendant le chargement, le QML se compile sur un autre fil : un avertissement y appellerait Python (qui
    # attend la fin du chargement) et l'appli se figeait sans rien dire (11/12). Erreurs relues juste apres.
    qInstallMessageHandler(None)
    view.setSource(QUrl.fromLocalFile(qml))
    qInstallMessageHandler(qt_message)
    if view.status() != QQuickView.Status.Ready:
        for e in view.errors():
            print(e.toString(), file=sys.stderr)
        return 1
    root = view.rootObject()
    settings = ctx["settings"]
    geo = settings.get("fenetre")
    scr = app.primaryScreen().availableGeometry()
    fill_work = False
    if geo and len(geo) == 4:
        r = QRect(*geo)
        # fenetre enregistree qui couvre toute la zone de travail : on rouvre « agrandie » (sinon Windows
        # garde coins arrondis et liseré sur une fenetre qui remplit l'ecran)
        fill_work = any(r.contains(s.availableGeometry().adjusted(2, 2, -2, -2)) for s in app.screens())
        if scr.intersects(r) or any(s.availableGeometry().intersects(r) for s in app.screens()):
            view.setGeometry(r)
        else:
            geo = None
    if not geo:
        w, h = min(1280, int(scr.width() * 0.8)), min(760, int(scr.height() * 0.8))
        view.setGeometry(QRect(scr.x() + (scr.width() - w) // 2, scr.y() + (scr.height() - h) // 2, w, h))
    mesure = _frame_meter(view, app)
    # toujours ouverte agrandie (11/12 : « etiree au maximum », comme toutes ses fenetres) ; la taille
    # enregistree ne sert plus qu'au bouton « Restaurer ». LECTEUR_TAILLE_LIBRE=1 : essais a taille fixe.
    audio_only = bool(files) and is_audio(files[0])
    if audio_only and os.environ.get("LECTEUR_TAILLE_LIBRE") != "1":
        if fill_work:
            w, h = min(1280, int(scr.width() * 0.8)), min(760, int(scr.height() * 0.8))
            view.setGeometry(QRect(scr.x() + (scr.width() - w) // 2, scr.y() + (scr.height() - h) // 2, w, h))
        # reduite dans la barre des taches ; rouverte, elle revient agrandie
        view.setProperty("_q_showWithoutActivating", True)      # Qt : SW_SHOWMINNOACTIVE, la main reste ailleurs
        view.setWindowStates(Qt.WindowState.WindowMinimized)
        view.show()
        fen.restore_to_max()
        view.setProperty("_q_showWithoutActivating", False)
    elif os.environ.get("LECTEUR_TAILLE_LIBRE") != "1" or settings.get("agrandie") or fill_work:
        if fill_work:      # taille « restaurer » raisonnable, puis agrandie
            w, h = min(1280, int(scr.width() * 0.8)), min(760, int(scr.height() * 0.8))
            view.setGeometry(QRect(scr.x() + (scr.width() - w) // 2, scr.y() + (scr.height() - h) // 2, w, h))
        view.showMaximized()
    else:
        view.show()
    view.apply_native_style()
    if os.environ.get("LECTEUR_TAILLE_LIBRE") != "1" and not audio_only:
        # s'ouvre en vrai plein ecran, comme un jeu (11/12) ; F ou Echap ramene a la fenetre agrandie
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: fen.setFullScreen(True))

    def save_geometry():
        if not fen.fullScreen and not fen.pip:
            settings.set("agrandie", fen.maximized)
            if not fen.maximized:
                g = view.geometry()
                settings.set("fenetre", [g.x(), g.y(), g.width(), g.height()])

    def on_quit():
        # filet : si l'arret du moteur video se bloque, le processus s'arrete quand meme (sinon il reste
        # dans le Gestionnaire des taches, sans fenetre, et intercepte les fichiers ouverts ensuite)
        import threading, time as _t
        def guard():
            _t.sleep(4)
            try:
                print("arret force : fermeture bloquee plus de 4 s", flush=True)
            finally:
                hard_exit(0)
        threading.Thread(target=guard, daemon=True).start()
        save_geometry()
        ctx["player"].shutdown()
    app.aboutToQuit.connect(on_quit)
    watch_hangs(app, view)
    try:
        from . import saccades
        saccades.install(app, view, ctx["player"])
    except Exception as e:
        print("saccades :", repr(e), flush=True)
    app.applicationStateChanged.connect(lambda s: ctx["prefs"].refresh())

    def open_files(lst):
        if lst:
            call(root, "openFile", os.path.abspath(lst[0]))
        if not (lst and is_audio(lst[0])):       # un son se lit sans voler la main
            fen.activate()
    server.openRequested.connect(open_files)
    if files:
        call(root, "openFile", os.path.abspath(files[0]))
    else:
        ctx["library"].ensure_resume_thumb()
    ctx["medialib"].refresh()          # bibliotheque : analyse des dossiers en arriere-plan
    code = app.exec()
    import shiboken6
    shiboken6.delete(view)        # interface detruite avant les objets Python qu'elle lit
    try:
        sys.stdout.flush(); sys.stderr.flush()
    except Exception:
        pass
    hard_exit(code)               # pas de fin d'interpreteur : libVLC / fils restants ne peuvent plus la bloquer
