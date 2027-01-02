"""Scenarios de test sans ecran : pilotent la vraie appli (souris, clavier simules), capturent les etats
et mesurent images recues / affichees + CPU. Lance par : Lecteur --selftest DOSSIER --scenario NOM."""
import atexit
import json
import os
import shutil
import tempfile
import time

import psutil
from PySide6.QtCore import QObject, QPointF, Qt, QTimer
from PySide6.QtQuick import QQuickItem

ROOT = os.environ.get("LECTEUR_MEDIA_ROOT", r"C:\Users\USER\projects\lecteur-video")
SINTEL = os.path.join(ROOT, "media-film", "sintel_trailer-720p.mp4")
PISTES = os.path.join(ROOT, "media-test", "sous-titres", "sintel_pistes.mkv")
SUBSIDE = os.path.join(ROOT, "media-test", "sous-titres", "sintel_sub.mp4")
H264 = os.path.join(ROOT, "media-test", "testsrc_1080p60_h264.mp4")
HEVC4K = os.path.join(ROOT, "media-test", "testsrc_4k30_hevc.mkv")
FEATURES = os.path.join(ROOT, "media-test", "features_1080p30.mkv")


class Runner(QObject):
    def __init__(self, app, host, root, ctx, fen, args):
        super().__init__()
        self.app, self.host, self.root, self.ctx, self.fen, self.args = app, host, root, ctx, fen, args
        self.player = ctx["player"]
        self.out = os.path.abspath(args.selftest)
        os.makedirs(self.out, exist_ok=True)
        self.report = {"scenario": args.scenario, "size": args.taille, "dpr": args.dpr, "steps": [], "measures": {},
                       "captures": [], "errors": []}
        self.steps = []
        self.i = 0
        self.t0 = time.perf_counter()
        self.proc = psutil.Process()
        self.proc.cpu_percent(None)
        self.temp_dirs = []             # dossiers d'essai fabriques : effaces a la fin, meme en cas d'echec
        atexit.register(self._nettoyer)
        getattr(self, "sc_" + args.scenario.replace("-", "_"))()

    def _nettoyer(self):
        if not self.temp_dirs:
            return
        try:                            # Windows refuse d'effacer un fichier ouvert : on lache d'abord la video
            self.player.mp.stop()
            self.player.thumbs.cancel()
            self.player.incrust.cancel()
        except Exception:
            pass
        while self.temp_dirs:
            d = self.temp_dirs.pop()
            for _ in range(20):
                shutil.rmtree(d, ignore_errors=True)
                if not os.path.exists(d):
                    break
                time.sleep(0.1)
            self.report.setdefault("nettoyage", []).append({"dossier": d, "efface": not os.path.exists(d)})

    # ---------- outils ----------
    def log(self, msg):
        line = f"[{time.perf_counter() - self.t0:6.2f}] {msg}"
        print(line, flush=True)
        self.report["steps"].append(line)

    def item(self, name):
        it = self.root.findChild(QQuickItem, name)
        if it is None:
            self.report["errors"].append("introuvable: " + name)
        return it

    def center(self, name):
        it = self.item(name)
        if it is None:
            return (0, 0)
        p = it.mapToScene(QPointF(it.width() / 2, it.height() / 2))
        return (p.x(), p.y())

    def at(self, name, fx, fy):
        it = self.item(name)
        p = it.mapToScene(QPointF(it.width() * fx, it.height() * fy))
        return (p.x(), p.y())

    def capture(self, name):
        img = self.host.grab()
        path = os.path.join(self.out, name + ".png")
        img.save(path)
        self.report["captures"].append(path)
        self.log(f"capture {name} {img.width()}x{img.height()}")

    def burst(self, prefix, n, every_ms, trigger=None, label="", probe=None):
        """Rafale d'images CONSECUTIVES (une toutes les every_ms, gardees en memoire puis ecrites) : prouve
        une animation image par image. trigger() est appele juste apres la premiere image."""
        shots = []
        t0 = [0.0]

        def shot():
            img = self.host.grab()
            shots.append((time.perf_counter() - t0[0], img, probe() if probe else ""))
            if len(shots) == 1 and trigger:
                trigger()
            if len(shots) < n:
                QTimer.singleShot(every_ms, shot)

        def begin():
            t0[0] = time.perf_counter()
            shot()

        def save():
            for k, (t, img, _) in enumerate(shots):
                img.save(os.path.join(self.out, f"{prefix}-{k:02d}.png"))
            self.log(f"rafale {prefix}: {len(shots)} images, instants ms "
                     + " ".join(str(round(t * 1000)) for t, _, _ in shots))
            if probe:
                self.log(f"rafale {prefix} etat: " + " ".join(str(v) for _, _, v in shots))
            self.report.setdefault("rafales", {})[prefix] = [(round(t * 1000), v) for t, _, v in shots]
            shots.clear()
        self.step(begin, wait=n * (every_ms + 12) + 300, label=label)
        self.step(save)

    def call(self, fn, *a):
        from .main import call
        call(self.root, fn, *a)

    def step(self, fn=None, wait=0, until=None, timeout=15000, label=""):
        self.steps.append((fn, wait, until, timeout, label))

    def start(self):
        QTimer.singleShot(300, self._next)

    def _next(self):
        if self.i >= len(self.steps):
            self.finish()
            return
        fn, wait, until, timeout, label = self.steps[self.i]
        self.i += 1
        if label:
            self.log(label)
        try:
            if fn:
                fn()
        except Exception as e:
            self.report["errors"].append(f"{label}: {e!r}")
            self.log(f"ERREUR {label}: {e!r}")
        if until:
            t_end = time.perf_counter() + timeout / 1000

            def poll():
                ok = False
                try:
                    ok = until()
                except Exception:
                    pass
                if ok or time.perf_counter() > t_end:
                    if not ok:
                        self.report["errors"].append("delai depasse: " + label)
                        self.log("delai depasse: " + label)
                    QTimer.singleShot(wait, self._next)
                else:
                    QTimer.singleShot(50, poll)
            QTimer.singleShot(50, poll)
        else:
            QTimer.singleShot(wait, self._next)

    def measure(self, key, seconds):
        """Echantillonne chaque seconde : images recues de VLC, images vues cote GUI, rendus, CPU."""
        b = self.player.bridge
        samples = []
        st = {"last": (b.frames_in, b.frames_sink, self.host.renders, time.perf_counter())}
        self.proc.cpu_percent(None)
        ncpu = psutil.cpu_count()

        def tick():
            fi, fs, rr, t = st["last"]
            now = time.perf_counter()
            dt = now - t
            cpu = self.proc.cpu_percent(None)
            samples.append({"recues_s": round((b.frames_in - fi) / dt, 1), "gui_s": round((b.frames_sink - fs) / dt, 1),
                            "rendus_s": round((self.host.renders - rr) / dt, 1), "cpu_1coeur": round(cpu, 1),
                            "cpu_machine": round(cpu / ncpu, 1), "ram_mo": round(self.proc.memory_info().rss / 1e6)})
            st["last"] = (b.frames_in, b.frames_sink, self.host.renders, now)
        timer = QTimer(self)
        timer.setInterval(1000)
        timer.timeout.connect(tick)

        def begin():
            st["last"] = (b.frames_in, b.frames_sink, self.host.renders, time.perf_counter())
            self.proc.cpu_percent(None)
            timer.start()

        def end():
            timer.stop()
            use = samples[1:] if len(samples) > 2 else samples
            avg = {k: round(sum(s[k] for s in use) / max(1, len(use)), 1) for k in (use[0] if use else {})}
            avg["video"] = f"{self.player.videoWidth}x{self.player.videoHeight}"
            avg["fps_source"] = round(getattr(self.player, "_fps", 0), 2)
            avg["vlc"] = self.player.stats()
            avg["premiere_image_ms"] = self.player.first_frame_ms
            self.report["measures"][key] = {"moyenne": avg, "echantillons": samples}
            self.log(f"mesure {key}: {json.dumps(avg, ensure_ascii=False)}")
        self.step(begin, wait=int(seconds * 1000), label=f"mesure {key} ({seconds} s)")
        self.step(end)

    def open(self, path, label):
        self.step(lambda: self.call("openFile", path), wait=0,
                  until=lambda: self.player.state == "playing" and self.player.bridge.frames_in > 3, label=label)

    def finish(self):
        self._nettoyer()
        self.report["erreurs_pont_video"] = list(self.player.bridge.errors) if hasattr(self.player, "bridge") else []
        self.report["duree_s"] = round(time.perf_counter() - self.t0, 1)
        with open(os.path.join(self.out, f"rapport-{self.args.scenario}.json"), "w", encoding="utf-8") as f:
            json.dump(self.report, f, ensure_ascii=False, indent=1, default=str)
        self.log(f"FIN erreurs={self.report['errors']} pont={self.report['erreurs_pont_video']}")
        self.app.quit()

    # ---------- scenarios ----------
    def sc_fumee(self):
        self.step(wait=800, label="accueil")
        self.step(lambda: self.capture("00-accueil"))
        self.open(SINTEL, "ouvre Sintel")
        self.step(wait=1500)
        self.step(lambda: self.capture("00-lecture"))

    def sc_fichier(self):
        """Ouvre le fichier passe par --media et capture 3 etats (diagnostic d'un fichier reel)."""
        self.open(self.args.media[0], "ouvre fichier")
        self.step(wait=2500)
        self.step(lambda: self.capture("f1-lecture"))
        self.step(wait=2500)
        self.step(lambda: self.capture("f2-lecture"))
        # image figee a 20:00 pour la comparer a ffmpeg (couleurs, HDR)
        self.step(lambda: self.player.pause(), wait=300)
        self.step(lambda: self.player.seek(int(os.environ.get("LECTEUR_SAUT_MS", "1200000"))), wait=3500, label="saut")
        self.step(lambda: self.report.setdefault("measures", {}).__setitem__("f3_temps_ms", self.player.time), wait=100)
        self.step(lambda: self.capture("f3-20min"))
        self.step(lambda: self.sous_titres_etat("f3"))

    def sc_debit(self):
        """Fluidite sur le fichier --media : 12 s de lecture a LECTEUR_SAUT_MS, images recues / vues / perdues + CPU."""
        self.open(self.args.media[0], "ouvre fichier")
        self.step(lambda: self.player.seek(int(os.environ.get("LECTEUR_SAUT_MS", "600000"))), wait=2500, label="saut")
        trous = []

        class Compteur(list):                       # tous les trous entre deux images (LECTEUR_SACCADE_SEUIL)
            def append(self, x):
                trous.append(round(x[1] * 1000))
                super().append(x)
        self.step(lambda: (trous.clear(), setattr(self.player.bridge, "gaps", Compteur())))
        self.measure("lecture", 12)
        self.step(lambda: self.log(f"trous entre images : {len(trous)}, pire {max(trous, default=0)} ms, "
                                   f"processeur machine {psutil.cpu_percent(None)} %"))

    def sous_titres_etat(self, nom):
        """Qui dessine les sous-titres : piste VLC active (incrustee dans l'image) + texte de l'appli.
        L'image brute recue de VLC est enregistree a part (<nom>-image-vlc.png) : sans notre texte."""
        p = self.player
        etat = {"cle": p._sub_key, "vlc_spu": p.mp.video_get_spu(), "texte_appli": p._sub_text,
                "extraits": sorted(p._extracted_files)}
        self.report.setdefault("sous_titres", {})[nom] = etat
        self.log(f"sous-titres {nom}: {etat}")
        img = self.ctx["videoBridge"].snapshot(1280)
        if img is not None:
            img.save(os.path.join(self.out, nom + "-image-vlc.png"))

    def _cue_mid(self, key, frac):
        """Instant (ms) au milieu d'une replique de la piste `key`, vers frac de la duree."""
        from . import subtitles
        p = self.player
        v = p._spu_info.get(int(key[4:]))
        cues = subtitles.load(p._extracted_files[v["ordinal"]])
        target = p.duration * frac
        s, e = min(((c[0], c[1]) for c in cues if c[1] - c[0] > 1200), key=lambda c: abs(c[0] - target))
        return (s + e) // 2

    def _menu_sub(self, label_part):
        """Choisit une piste dans le VRAI menu sous-titres (clic souris simule sur la ligne)."""
        h = self.host
        h.mouse("move", 700, 400)
        h.click(*self.center("subBtn"))

        def pick():
            keys = self.player.subtitleTracks
            i = next(i for i, t in enumerate(keys) if label_part.lower() in (t["label"] + " " + t["detail"]).lower())
            m = self.item("subMenu")
            pt = m.mapToScene(QPointF(m.width() / 2, 6 + i * 38 + 19))
            self.log(f"menu : clic sur « {keys[i]['label']} {keys[i]['detail']} »")
            h.click(pt.x(), pt.y())
        QTimer.singleShot(700, pick)

    def _saut_capture(self, nom, ms_fn):
        self.step(lambda: self.player.pause(), wait=300)
        self.step(lambda: self.player.seek(ms_fn()), wait=3000, label=f"saut {nom}")
        self.step(lambda: self.capture(nom))
        self.step(lambda: self.sous_titres_etat(nom))

    def sc_sous_titres(self):
        """Une seule source de sous-titres : pistes par defaut, puis FR complet -> anglais -> desactives via le menu."""
        p = self.player
        self.open(self.args.media[0], "ouvre fichier")
        self.step(None, wait=300, until=lambda: p._scans >= 1, timeout=30000, label="pistes choisies")
        self.step(lambda: self.log(f"cle par defaut {p._sub_key} pistes {json.dumps(p.subtitleTracks, ensure_ascii=False)}"))
        self.step(lambda: self.sous_titres_etat("s0-avant-extraction"), wait=200)
        self.step(None, wait=500, until=lambda: bool(p._extracted_files), timeout=240000, label="extraction prete")
        self.step(lambda: self.sous_titres_etat("s0-apres-extraction"), wait=200)
        self._saut_capture("s1-defaut", lambda: self._cue_mid(p._sub_key, 0.25))
        self._saut_capture("s2-defaut", lambda: self._cue_mid(p._sub_key, 0.55))
        self.step(lambda: self._menu_sub(os.environ.get("LECTEUR_ST_AUTRE", "english")), wait=1800, label="menu -> autre langue")
        self._saut_capture("s3-autre", lambda: self._cue_mid(p._sub_key, 0.4))
        self.step(lambda: self._menu_sub("désactiv"), wait=1800, label="menu -> desactives")
        self.step(lambda: self.capture("s4-desactives"))
        self.step(lambda: self.sous_titres_etat("s4-desactives"))

    def session_etat(self, nom):
        from . import audiosession
        p = self.player
        etat = {"session": audiosession.state(), "appli_volume": p.volume, "appli_muet": p.muted,
                "vlc_volume": p.mp.audio_get_volume(), "vlc_muet": p.mp.audio_get_mute()}
        self.report.setdefault("son", {})[nom] = etat
        self.log(f"son {nom}: {etat}")

    def sc_son(self):
        """Session audio Windows (LECTEUR_SON_REEL=1, reglages "muted": true => inaudible). LECTEUR_SON_ETAPES :
        'demute' (volume appli 1 % puis on retire la coupure), 'zero' (laisse la session a 0 % en partant)."""
        from . import audiosession
        p = self.player
        etapes = os.environ.get("LECTEUR_SON_ETAPES", "")
        self.open(self.args.media[0], "ouvre fichier")
        self.step(lambda: self.session_etat("t0-lecture"), wait=3000)
        self.step(lambda: self.session_etat("t3s"))
        if "demute" in etapes:
            self.step(lambda: p.toggleMute(), wait=1500, label="demute via l'appli")
            self.step(lambda: self.session_etat("apres-demute"))
            self.step(lambda: p.toggleMute(), wait=800, label="recoupe")
            self.step(lambda: self.session_etat("apres-recoupe"))
        if "zero" in etapes:
            def zero():
                v = audiosession._session()
                v.SetMasterVolume(0.0, None)
            self.step(zero, wait=500, label="session mise a 0 % (simulation du bug)")
            self.step(lambda: self.session_etat("session-zero"))
            self.step(lambda: p._check_session(), wait=500, label="reparation (meme code qu'au demarrage)")
            self.step(lambda: self.session_etat("apres-reparation"))
        self.step(lambda: p.pause(), wait=300)

    def sc_complet(self):
        h = self.host
        self.step(wait=900, label="accueil vide")
        self.step(lambda: self.capture("01-accueil-vide"))
        self.open(SINTEL, "ouvre Sintel")
        self.step(lambda: h.mouse("move", 700, 400), wait=1600)
        self.step(lambda: self.capture("02-lecture-controles"))
        self.step(lambda: h.key(Qt.Key.Key_Space, " "), wait=200, label="pause (Espace)")
        self.step(lambda: h.mouse("move", 720, 420), wait=900)
        self.step(lambda: self.capture("03-pause"))
        self.step(None, wait=200, until=lambda: self.ctx["thumbs"].count > 5, timeout=20000, label="attend les vignettes")
        self.step(lambda: h.mouse("move", *self.at("timeline", 0.6, 0.5)), wait=700, label="survol timeline")
        self.step(lambda: self.capture("04-survol-timeline"))
        self.step(lambda: h.mouse("move", 720, 300), wait=400)
        self.step(lambda: h.click(*self.center("subBtn")), wait=700, label="menu sous-titres")
        self.step(lambda: self.capture("05-menu-sous-titres"))
        self.step(lambda: h.click(*self.center("audBtn")), wait=700, label="menu audio")
        self.step(lambda: self.capture("06-menu-audio"))
        self.step(lambda: h.click(*self.center("moreBtn")), wait=700, label="menu plus")
        self.step(lambda: self.capture("07-menu-plus"))
        self.step(lambda: h.key(Qt.Key.Key_Escape), wait=500, label="Echap ferme le menu")
        self.step(lambda: h.click(*self.center("loopBtn")), wait=600, label="boucle activee")
        self.step(lambda: self.capture("07b-boucle"))
        self.step(lambda: None if self.player.loop else self.report["errors"].append("boucle inactive apres clic"))
        self.step(lambda: h.click(*self.center("loopBtn")), wait=400, label="boucle coupee")
        self.step(lambda: h.mouse("move", *self.center("volBtn")), wait=700, label="survol volume")
        self.step(lambda: self.capture("08-volume"))
        self.step(lambda: h.mouse("move", 720, 300), wait=500)
        self.step(lambda: self.player.seek(30000), wait=800, label="Sintel a 0:30 (pour la reprise)")
        # sous-titres : MKV avec pistes texte integrees (extraites par ffmpeg puis dessinees par l'appli)
        self.open(PISTES, "ouvre MKV a pistes")
        self.step(None, wait=300, until=lambda: len(self.player.subtitleTracks) > 2, label="pistes detectees")
        self.step(lambda: self.log("pistes ST " + json.dumps(self.player.subtitleTracks, ensure_ascii=False)
                                   + " | audio " + json.dumps(self.player.audioTracks, ensure_ascii=False)))
        self.step(lambda: h.click(*self.center("subBtn")), wait=700, label="menu sous-titres (vraies pistes)")
        self.step(lambda: self.capture("05b-menu-sous-titres-pistes"))
        self.step(lambda: h.click(*self.center("audBtn")), wait=700)
        self.step(lambda: self.capture("06b-menu-audio-pistes"))
        self.step(lambda: h.key(Qt.Key.Key_Escape), wait=300)
        self.step(lambda: self.player.selectSubtitle(self.player.subtitleTracks[1]["key"]), wait=0,
                  until=lambda: self.player._cues is not None, timeout=20000, label="choisit Francais (texte extrait)")
        self.step(lambda: self.player.seek(7500), wait=300)
        self.step(lambda: h.mouse("move", 720, 300), wait=700)
        self.step(lambda: self.capture("09-sous-titres-controles"))
        self.step(lambda: self.log(f"toast apres saut a 0:07: {self.item('playerView').property('toastShown')}"))
        def force_toast():
            pv = self.item("playerView")
            pv.setProperty("toastAt", self.player.time)
            pv.setProperty("toastShown", True)
        self.step(force_toast, wait=600, label="toast affiche avec sous-titres")
        self.step(lambda: self.capture("09d-sous-titres-toast"))
        self.step(lambda: self.item("playerView").setProperty("toastShown", False), wait=400)
        self.step(None, wait=3300, label="attend le masquage auto")
        self.step(lambda: self.capture("09b-sous-titres-seuls"))
        self.step(lambda: self.log(f"ui masquee: {not self.item('playerView').property('uiShown')}"))
        self.burst("09e-remontee", 24, 16, trigger=lambda: h.mouse("move", 700, 380), label="sous-titres remontent avec les controles, rafale")
        self.step(lambda: self.player.selectSubtitle(self.player.subtitleTracks[3]["key"]), wait=300, label="piste ASS (VLC)")
        self.step(lambda: self.player.seek(13500), wait=1500)
        self.step(lambda: self.capture("09c-sous-titres-ass-vlc"))
        # retour a l'accueil : zoom vers la vignette, images consecutives
        self.step(lambda: self.player.seek(28000), wait=1200)
        self.step(lambda: h.mouse("move", 700, 400), wait=300)
        zp = lambda: (f"{self.root.findChild(QObject, 'zoomState').property('p'):.3f}"
                      if self.root.property('zooming') else "fini")
        self.burst("10-zoom", 40, 16, trigger=lambda: h.click(*self.center("backBtn")),
                   label="retour accueil (zoom), rafale", probe=zp)
        self.step(None, wait=500)
        self.step(lambda: self.capture("11-accueil-rempli"))
        def hero_rect():
            it = self.item("heroThumb")
            p = it.mapToScene(QPointF(0, 0))
            self.report["hero_rect"] = [round(p.x()), round(p.y()), round(it.width()), round(it.height())]
        self.step(hero_rect)
        self.burst("12-zoom-retour", 40, 16, trigger=lambda: h.click(*self.center("heroThumb")),
                   label="carte Reprendre -> lecteur (zoom), rafale", probe=zp)
        self.step(None, wait=600)
        self.step(lambda: self.capture("12b-lecteur-apres-zoom"))
        # reprise : rouvrir Sintel (position gardee) -> toast
        self.open(SINTEL, "rouvre Sintel (reprise)")
        self.step(lambda: h.mouse("move", 700, 400), wait=900)
        self.step(lambda: self.capture("13-reprise"))
        self.step(lambda: self.log(f"temps apres reprise: {self.player.time} ms"))
        self.step(lambda: self.log(f"toast visible: {self.item('playerView').property('toastShown')}"), wait=4300)
        self.step(lambda: self.log(f"toast apres 4,3 s: {self.item('playerView').property('toastShown')}"))
        # mesures
        self.open(H264, "1080p60 H.264")
        self.step(wait=1500)
        self.measure("1080p60_h264", 8)
        self.step(lambda: self.capture("14-1080p60"))
        self.open(HEVC4K, "4K30 HEVC")
        self.step(lambda: self.player.setLoop(True))      # fichier de 10 s : en boucle pour les deux mesures
        self.step(lambda: h.mouse("move", 700, 400), wait=800)
        self.measure("4k30_hevc_controles_visibles", 4)
        self.step(lambda: self.capture("15-4k"))
        self.step(wait=2900, label="4K, controles masques")
        self.step(lambda: self.player.seek(0), wait=600, label="retour a 0 (eviter la boucle pendant la mesure)")
        self.measure("4k30_hevc_sans_controles", 5)
        self.step(lambda: self.call("goHome"), wait=900)
        self.step(lambda: self.capture("16-accueil-final"))

    def sc_etroit(self):
        self.open(SINTEL, "ouvre Sintel (fenetre etroite)")
        self.step(lambda: self.player.seek(27000), wait=900)
        self.step(lambda: self.host.key(Qt.Key.Key_Space, " "), wait=500)
        self.step(lambda: self.host.mouse("move", 300, 200), wait=900)
        self.step(lambda: self.capture("20-etroit-pause"))
        self.step(lambda: self.call("goHome"), wait=900)
        self.step(lambda: self.capture("21-etroit-accueil"))

    def sc_pip(self):
        media = self.args.media[0] if self.args.media else SINTEL
        self.open(media, "ouvre " + os.path.basename(media))
        self.step(lambda: self.player.seek(int(os.environ.get("LECTEUR_SAUT_MS", "21000"))), wait=600 if media == SINTEL else 3000)
        self.step(lambda: self.fen.setPip(True, 16 / 9), wait=300, label="image dans l'image")
        self.step(lambda: self.host.mouse("move", 200, 120), wait=900)
        self.step(lambda: self.capture("22-pip"))

    def sc_solide(self):
        self.open(SINTEL, "ouvre Sintel (transparence coupee)")
        self.step(lambda: self.player.seek(27000), wait=900)
        self.step(lambda: self.host.key(Qt.Key.Key_Space, " "), wait=500)
        self.step(lambda: self.host.click(*self.center("moreBtn")), wait=800)
        self.step(lambda: self.capture("23-sans-transparence"))

    def sc_hidpi(self):
        self.open(SINTEL, "ouvre Sintel (densite 2x)")
        self.step(lambda: self.player.seek(27000), wait=900)
        self.step(lambda: self.host.key(Qt.Key.Key_Space, " "), wait=500)
        self.step(lambda: self.host.mouse("move", 600, 300), wait=900)
        self.step(lambda: self.capture("24-densite-2x"))

    def sc_survol(self):
        h = self.host
        names = ["audBtn", "volBtn", "moreBtn", "optGlass", "volBubble", "playerView"]

        def dump(tag):
            vals = []
            for n in names:
                it = self.item(n)
                vals.append(f"{n}:h={it.property('hovered')}")
            vb = self.item("volBubble")
            pv = self.item("playerView")
            vals.append(f"vol.open={vb.property('open')} p={vb.property('p'):.2f} sh={vb.property('shapeOpacity'):.2f} "
                        f"ui={pv.property('uiShown')} menu={pv.property('openMenu')!r}")
            self.log(tag + " " + " ".join(vals))
        self.open(SINTEL, "ouvre")
        self.step(lambda: h.key(Qt.Key.Key_Space, " "), wait=300)
        self.step(lambda: h.mouse("move", *self.center("audBtn")), wait=300)
        self.step(lambda: dump("sur audio"))
        self.step(lambda: h.mouse("move", *self.center("volBtn")), wait=100)
        for k in range(6):
            self.step(lambda k=k: dump(f"vol t{k}"), wait=100)
        self.step(lambda: self.capture("dbg-vol"))
        self.step(lambda: h.mouse("move", 700, 300), wait=500)
        self.step(lambda: dump("au centre"))
        self.step(lambda: h.key(Qt.Key.Key_Space, " "), wait=3500, label="lecture, attend 3,5 s")
        self.step(lambda: dump("apres attente"))

    def sc_retour(self):
        h = self.host
        self.open(SINTEL, "ouvre")
        self.step(lambda: self.player.seek(30000), wait=1500)
        self.step(lambda: h.mouse("move", 700, 400), wait=300)
        self.step(lambda: self.log(f"back center {self.center('backBtn')} page={self.root.property('page')}"))
        self.step(lambda: h.click(*self.center("backBtn")), wait=100, label="clic retour")
        self.step(lambda: self.log(f"page={self.root.property('page')} zooming={self.root.property('zooming')} "
                                   f"homeOn={self.root.property('homeOn')} playerOn={self.root.property('playerOn')}"), wait=900)
        self.step(lambda: self.log(f"page={self.root.property('page')} zooming={self.root.property('zooming')} "
                                   f"homeOn={self.root.property('homeOn')} playerOn={self.root.property('playerOn')}"))
        self.step(lambda: self.capture("dbg-retour"))

    def sc_toast(self):
        h = self.host
        self.open(PISTES, "ouvre MKV")
        self.step(None, wait=300, until=lambda: len(self.player.subtitleTracks) > 2, label="pistes")
        self.step(lambda: self.player.selectSubtitle(self.player.subtitleTracks[1]["key"]), wait=0,
                  until=lambda: self.player._cues is not None, timeout=20000, label="francais")
        self.step(lambda: self.player.seek(7500), wait=300)
        self.step(lambda: h.mouse("move", 720, 300), wait=500)

        def force():
            pv = self.item("playerView")
            pv.setProperty("toastAt", self.player.time)
            pv.setProperty("toastShown", True)
        self.step(force)
        for k in range(5):
            self.step(lambda: self.log(f"toastShown={self.item('playerView').property('toastShown')} "
                                       f"op={self.item('toast').property('opacity')} at={self.item('playerView').property('toastAt')} "
                                       f"t={self.player.time} ui={self.item('playerView').property('uiShown')}"), wait=150)
        self.step(lambda: self.capture("dbg-toast"))

    def sc_accueil(self):
        """Accueil refait (11/12) : vitrine, survol des vignettes et des boutons, onglets. Donnees : LECTEUR_DATA."""
        h = self.host
        self.step(wait=2500)
        self.step(lambda: self.capture("30-accueil"))
        for name, x, y in [("31-survol-reprendre", 215, 800), ("32-survol-lecture", 130, 566),
                           ("33-survol-tous", 300, 566), ("34-survol-onglet", 727, 44)]:
            self.step(lambda x=x, y=y: h.mouse("move", x, y), wait=600)
            self.step(lambda n=name: self.capture(n))
        self.step(lambda: h.wheel(700, 500, -900), wait=500)
        self.step(lambda: h.mouse("move", 480, 760), wait=600)
        self.step(lambda: self.capture("35-survol-film"))
        self.step(lambda: h.wheel(700, 500, 2000), wait=300)
        self.step(lambda: h.click(727, 44), wait=900, label="onglet Series")
        self.step(lambda: self.capture("36-series"))
        self.step(lambda: h.mouse("move", 170, 400), wait=600)
        self.step(lambda: self.capture("37-survol-affiche"))
        self.step(lambda: h.click(645, 44), wait=900, label="retour Accueil")
        self.step(lambda: self.capture("38-retour-accueil"))

    def sc_vide(self):
        self.step(wait=1000)
        self.step(lambda: self.capture("25-sans-vlc"))

    # ---------- sous-titres et texte incruste dans l'image ----------
    def verifie(self, nom, ok, detail=""):
        self.report.setdefault("verifications", []).append({"nom": nom, "ok": bool(ok), "detail": str(detail)})
        self.log(("OK    " if ok else "ECHEC ") + nom + (f" ({detail})" if detail else ""))
        if not ok:
            self.report["errors"].append("echec: " + nom)

    def _logique_incrustes(self):
        """Regles pures : consignes de position du fichier, sequences de cartons, logo permanent, bandes noires."""
        from . import incrustes, subtitles
        v = self.verifie
        ass = ("[Script Info]\nScriptType: v4.00+\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, "
               "Alignment, MarginV\nStyle: Default,Arial,20,&Hffffff,2,10\nStyle: Haut,Arial,20,&Hffffff,8,10\n\n"
               "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
               "Dialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,Sans consigne\n"
               "Dialogue: 0,0:00:03.00,0:00:04.00,Haut,,0,0,0,,Style du haut\n"
               "Dialogue: 0,0:00:05.00,0:00:06.00,Default,,0,0,0,,{\\an2}Bas impose\n"
               "Dialogue: 0,0:00:07.00,0:00:08.00,Haut,,0,0,0,,{\\an2}Balise avant le style\n")
        pos = [c[3] for c in subtitles.parse_ass(ass)]
        v("ASS : alignement du style et balises", pos == [None, "top", "bottom", "bottom"], pos)
        ssa = ("[Script Info]\nScriptType: v4.00\n\n[V4 Styles]\nFormat: Name, Fontname, Fontsize, Alignment\n"
               "Style: Titre,Arial,20,6\nStyle: Default,Arial,20,2\n\n[Events]\n"
               "Format: Marked, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
               "Dialogue: Marked=0,0:00:01.00,0:00:02.00,Titre,,0,0,0,,Vieux SSA haut\n"
               "Dialogue: Marked=0,0:00:03.00,0:00:04.00,Default,,0,0,0,,{\\a6}Balise SSA haut\n")
        pos = [c[3] for c in subtitles.parse_ass(ssa)]
        v("SSA ancien : alignements 5 a 7 et balise \\a", pos == ["top", "top"], pos)
        vtt = ("WEBVTT\n\n00:01.000 --> 00:02.000 line:0\nHaut\n\n00:03.000 --> 00:04.000 line:-1\nBas impose\n\n"
               "00:05.000 --> 00:06.000 position:50% line:10%\nHaut en pourcentage\n\n"
               "00:07.000 --> 00:08.000 line:90%,end\nBas en pourcentage\n\n00:09.000 --> 00:10.000\nSans consigne\n\n"
               "00:11.000 --> 00:12.000 line:14\nQuatorzieme ligne depuis le haut\n")
        pos = [c[3] for c in subtitles.parse_vtt(vtt)]
        v("WebVTT : reglage line:", pos == ["top", "bottom", "top", "bottom", None, "bottom"], pos)
        txt, top, s, e = subtitles.Cues(subtitles.parse_ass(ass)).at(3500)
        v("Cues.at : texte, position, debut et fin de la replique", (txt, top, s, e) == ("Style du haut", "top", 3000, 4000),
          (txt, top, s, e))
        carton = [0.2, 0.78, 0.5, 0.88]
        logo = [0.8, 0.86, 0.92, 0.9]
        textes = [[6000, 9000] + carton, [12500, 15500] + carton, [0, 75000] + logo]
        v("replique pendant un carton : zone transmise", incrustes.zones_for(textes, 6500, 8500) == [carton],
          incrustes.zones_for(textes, 6500, 8500))
        v("replique entre deux cartons proches : reste en haut", incrustes.zones_for(textes, 10000, 12000) == [carton])
        v("replique loin du generique : aucune zone", incrustes.zones_for(textes, 30000, 32000) == [])
        v("logo permanent (plus d'une minute) ignore", incrustes.zones_for(textes, 2000, 4000) == [])
        morceaux = [[0, 20000] + logo, [21000, 45000] + logo, [46500, 75000] + logo]     # vu par intermittence
        v("logo permanent vu en morceaux : ignore", incrustes.zones_for(morceaux, 30000, 32000) == [],
          incrustes.zones_for(morceaux, 30000, 32000))
        # logo clair sur fond qui s'eclaircit par cycles : vu 3,75 s puis perdu 2,5 s, pendant toute la video
        clignote = [[t, t + 3750] + logo for t in range(1500, 72000, 6250)] + [[6000, 9000] + carton]
        v("logo permanent vu par intermittence : ignore, et il ne prolonge pas le generique",
          incrustes.zones_for(clignote, 30000, 32000) == [] and incrustes.zones_for(clignote, 6500, 8500) == [carton],
          (incrustes.zones_for(clignote, 30000, 32000), incrustes.zones_for(clignote, 6500, 8500)))
        noms = [[250000 + i * 5000, 253000 + i * 5000, 0.2, 0.8, 0.3 + 0.03 * (i % 5), 0.84] for i in range(20)]
        v("generique de 100 s : aucun carton pris pour un logo",
          len(incrustes.without_permanent(noms)) == len(noms), len(incrustes.without_permanent(noms)))
        # logo de chaine present depuis le debut, analyse en cours (vue jusqu'a t) : avant la minute qui le fait
        # reconnaitre, il ne doit pas etirer le generique jusqu'a la premiere replique (31/12, 1 essai sur 3)
        logo, rouge = [0.79, 0.8639, 0.92, 0.8917], (0.1, 0.80, 0.9, 0.93)   # place reservee : 80 % de la largeur
        gen = [[6000, 9000, 0.2, 0.83, 0.41, 0.87], [12500, 15500, 0.2, 0.83, 0.43, 0.87]]
        for coupe in (False, True):              # logo vu d'un trait, puis par morceaux (fond clair par moments)
            faux_haut, rates = [], []
            for t in range(6000, 75000, 250):
                bouts = [[a, min(t, a + 5000)] for a in range(0, t, 7000)] if coupe else [[0, t]]
                vus = [[a, b, *logo] for a, b in bouts if b - a >= 1250]
                vus += [[a, min(b, t), *z] for a, b, *z in gen if t >= a + 1250]
                # par morceaux : rien ne distingue le logo d'un carton avant la minute
                live = [i for i in vus if i[1] == t]
                finis = [i for i in vus if i[1] != t]
                if (not coupe or t >= 60250) and incrustes.touche(incrustes.zones_for(finis, 2000, 4000, live), *rouge):
                    faux_haut.append(t)
                if t >= 16000 and not incrustes.touche(incrustes.zones_for(finis, 10000, 12000, live), *rouge):
                    rates.append(t)
            nom = "logo vu par morceaux" if coupe else "logo"
            v(f"{nom}, analyse en cours : replique d'avant le generique en bas", not faux_haut, faux_haut[:6])
            v(f"{nom}, analyse en cours : replique entre deux cartons en haut", not rates, rates[:6])
        # film 2,39:1 dans une fenetre 16:9 : bas du sous-titre dans la bande noire (y > 1 en fraction d'image)
        boite = (0.1, 0.868, 0.9, 1.04)
        v("bande noire : texte incruste au-dessus du sous-titre, on ne bouge pas",
          not incrustes.touche([[0.2, 0.80, 0.5, 0.86]], *boite))
        v("bande noire : texte incruste sous le haut du sous-titre, on monte", incrustes.touche([[0.2, 0.90, 0.5, 0.96]], *boite))

    def _video_essai(self, dossier, nom, w, h, duree, cartons, srt):
        """Video fabriquee par ffmpeg : fond en mouvement + texte incruste (drawtext, fondu), et ses sous-titres."""
        from . import jobs, paths
        font = os.path.join(paths.FONTS, "InstrumentSans-VF.ttf").replace("\\", "/").replace(":", "\\:")
        vf = []
        for (a, b, x, y, size, text) in cartons:
            alpha = f"if(lt(t,{a}+0.4),(t-{a})/0.4,if(gt(t,{b}-0.4),({b}-t)/0.4,1))"
            vf.append(f"drawtext=fontfile='{font}':text='{text}':fontsize={size}:fontcolor=white:x={x}*w:y={y}*h:"
                      f"alpha='{alpha}':enable='between(t,{a},{b})'")
        out = os.path.join(dossier, nom + ".mp4")
        code, err = jobs.run(["-y", "-f", "lavfi", "-i", f"gradients=s={w}x{h}:r=25:speed=0.04:seed=7:nb_colors=2:c0=0x0fc7b0:c1=0xf2a9e8:d={duree}",
                              "-vf", ",".join(vf), "-c:v", "libx264", "-preset", "ultrafast", "-g", "50", "-pix_fmt",
                              "yuv420p", out], timeout=300)
        with open(os.path.join(dossier, nom + ".fr.srt"), "w", encoding="utf-8") as f:
            for i, (a, b, t) in enumerate(srt, 1):
                ts = lambda s: f"00:{int(s) // 60:02d}:{int(s) % 60:02d},{int(round(s * 1000)) % 1000:03d}"
                f.write(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n\n")
        if code != 0:
            self.report["errors"].append("video d'essai: " + err[-300:])
        return out

    def _etat_st(self):
        """Etat affiche : texte, consigne du fichier, zones, et position reelle du texte dans la vue (haut/bas)."""
        it = self.item("subText")
        pv = self.item("playerView")
        y = it.property("y") if it is not None else -1
        hpv = pv.property("height") if pv is not None else 1
        return {"texte": self.player.subtitleText, "fichier_haut": self.player.subtitleTop,
                "zones": self.player.subtitleZones, "y": round(y, 1), "en_haut": y < hpv / 2}

    def _attend_replique(self, debut_s, fin_s):
        p = self.player
        mid = int((debut_s + fin_s) / 2 * 1000)
        self.step(lambda: p.pause(), wait=200)
        self.step(lambda: p.seek(mid), wait=200, until=lambda: p.subtitleText != "" and abs(p.time - mid) < 400,
                  timeout=8000, label=f"saut a {mid} ms")

    def sc_incrust_reel(self):
        """Fichier --media : attend l'analyse, puis capture l'appli aux instants LECTEUR_CAPTURES (ms, separes par
        des virgules) avec l'etat des sous-titres (en haut ou en bas, zones)."""
        p = self.player
        instants = [int(v) for v in os.environ.get("LECTEUR_CAPTURES", "275000").split(",")]
        self.open(self.args.media[0], "ouvre fichier")
        # premiere replique en lecture normale depuis le debut : decidee avec ce que l'analyse, lancee a
        # l'ouverture, a deja vu
        self.step(None, wait=0, until=lambda: p.subtitleText != "", timeout=20000, label="premiere replique")
        self.step(lambda: self.log(f"premiere replique a {p.time} ms : {self._etat_st()}"))
        self.step(lambda: self.report.__setitem__("premiere_replique", {"ms": p.time, **self._etat_st()}))
        self.step(lambda: self.capture("reel-premiere"))
        self.step(None, wait=300, until=lambda: p._cues is not None, timeout=240000, label="sous-titres prets")
        self.step(None, wait=300, until=lambda: p.incrust.covered(0, max(instants) + 10000), timeout=600000,
                  label="analyse prete")
        for ms in instants:
            self.step(lambda: p.pause(), wait=300)
            self.step(lambda ms=ms: p.seek(ms), wait=3500, label=f"saut {ms} ms")
            self.step(lambda ms=ms: self.log(f"etat {ms}: {self._etat_st()}"))
            self.step(lambda ms=ms: self.report.setdefault("etats", {}).__setitem__(str(ms), self._etat_st()))
            self.step(lambda ms=ms: self.capture(f"reel-{ms}"))

    def sc_st_demarrage(self):
        """Qui dessine les sous-titres au demarrage (cache vide) : fichier --media ouvert, lu LECTEUR_DUREE_S secondes
        (120 par defaut) depuis le debut, ou depuis LECTEUR_SAUT_MS (saut 3 s apres l'ouverture). Releve toutes les
        50 ms : piste incrustee par VLC, texte de l'appli. Puis, pour chaque replique vue : dessinee par l'appli, par
        VLC, ou manquee ; delai entre l'ouverture et les premieres repliques pretes."""
        p = self.player
        duree = float(os.environ.get("LECTEUR_DUREE_S", "120"))
        saut = int(os.environ.get("LECTEUR_SAUT_MS", "0"))
        # LECTEUR_ST_ORDINAL : piste texte a choisir d'office (fichier d'essai sans langue). LECTEUR_ST_PANNE=1 :
        # l'extraction ne rend jamais rien (ffmpeg en echec, disque bloque) : VLC doit dessiner apres GAP_S.
        force = os.environ.get("LECTEUR_ST_ORDINAL")
        # LECTEUR_ST_PANNE=2 : le fichier entier n'arrive jamais (gros fichier, disque lent) : les fenetres doivent
        # s'enchainer seules ; les repliques attendues viennent alors de LECTEUR_ST_REF.
        panne = os.environ.get("LECTEUR_ST_PANNE") == "1"
        lente = os.environ.get("LECTEUR_ST_PANNE") == "2"
        from . import subtitles as _st
        if panne:
            _st.extract_text_tracks = lambda *a, **k: None
        if lente:
            vrai = _st.jobs.run          # 1800 = delai de l'extraction du fichier entier (subtitles)
            _st.jobs.run = lambda a, timeout=None: (time.sleep(3600), (-1, "essai"))[1] if timeout == 1800 \
                else vrai(a, timeout)
        # LECTEUR_ST_PANNE=3 : la lecture des pistes par ffmpeg (« -i ») echoue 4 fois apres 5 s, comme le 31/12 au
        # lancement sur un PC sature : notre texte doit quand meme finir par prendre la main.
        sonde = os.environ.get("LECTEUR_ST_PANNE") == "3"
        essais = []
        if sonde:
            vrai_run = _st.jobs.run

            def run_sature(a, *r, **k):
                if a[0] != "-i":
                    return vrai_run(a, *r, **k)
                essais.append(time.perf_counter())
                if len(essais) > 4:
                    return vrai_run(a, *r, **k)
                time.sleep(5)
                return -1, "delai depasse"
            _st.jobs.run = run_sature
        rel = []
        t_open = {}

        def sample():
            if "t" not in t_open:
                return
            if force is not None and "choisie" not in t_open:
                tid = next((t for t, v in p._spu_info.items() if v["text"] and v["ordinal"] == int(force)), None)
                if tid is not None:
                    t_open["choisie"] = True
                    p.selectSubtitle(f"vlc:{tid}")
            rel.append((round(time.perf_counter() - t_open["t"], 3), p.time, p.mp.video_get_spu(), p._sub_key,
                        bool(p.subtitleText), p._cues is not None))
        timer = QTimer(self)
        timer.setInterval(50)
        timer.timeout.connect(sample)

        def ouvre():
            t_open["t"] = time.perf_counter()
            timer.start()
            self.call("openFile", self.args.media[0])
        self.step(ouvre, wait=0, until=lambda: p.state == "playing" and p.bridge.frames_in > 3, label="ouvre")
        if saut:
            self.step(None, wait=3000)
            self.step(lambda: p.seek(saut), wait=0, label=f"saut a {saut} ms")
        premiere = {}

        def guette():
            if p.subtitleText and "ok" not in premiere:
                premiere["ok"] = True
                self.capture("st-premiere-replique")
                self.sous_titres_etat("st-premiere")
            return p.time >= saut + duree * 1000
        self.step(None, wait=0, until=guette, timeout=int(duree * 1000) + 60000, label=f"lecture {duree:.0f} s")
        self.step(timer.stop)
        if panne:
            def bilan_panne():
                choix = next((r[0] for r in rel if r[3].startswith("vlc:")), None)
                vlc = next((r[0] for r in rel if r[2] >= 0), None)
                b = {"piste_choisie_s": choix, "vlc_dessine_a_s": vlc,
                     "releves_texte_appli": sum(1 for r in rel if r[4]), "releves": len(rel)}
                self.report["bilan_st"] = b
                self.log("bilan panne " + json.dumps(b, ensure_ascii=False))
                self.verifie("filet : VLC dessine quand notre texte ne vient pas",
                             vlc is not None and choix is not None and 2.5 <= vlc - choix <= 6, f"{b}")
            self.step(lambda: self.capture("st-panne"))          # la lettre de VLC doit etre la notre (police.py)
            self.step(bilan_panne)
            return
        if sonde:
            def bilan_sonde():
                fin = rel[-20:]
                b = {"essais": len(essais), "texte_appli_pret_s": next((r[0] for r in rel if r[5]), None),
                     "vlc_dessine_a_la_fin": any(r[2] >= 0 for r in fin), "analyse_image_partie": p.incrust._dur > 0}
                self.report["bilan_st"] = b
                self.log("bilan sonde " + json.dumps(b, ensure_ascii=False))
                self.verifie("lecture des pistes en echec au lancement : notre texte prend la main",
                             b["texte_appli_pret_s"] is not None and not b["vlc_dessine_a_la_fin"], f"{b}")
                self.verifie("lecture des pistes en echec au lancement : l'analyse de l'image part quand meme",
                             b["analyse_image_partie"], f"{b}")
            self.step(bilan_sonde)
            return
        if not lente:
            self.step(None, wait=200, until=lambda: bool(p._extracted_files), timeout=600000,
                      label="extraction complete")

        def bilan():
            from . import subtitles
            key = rel[-1][3] if rel else ""
            v = p._spu_info.get(int(key[4:])) if key.startswith("vlc:") else None
            f = os.environ.get("LECTEUR_ST_REF") or (p._extracted_files.get(v["ordinal"]) if v else None)
            cues = subtitles.load(f) if f else []
            lo, hi = saut, saut + duree * 1000
            rows = []
            for s, e, txt, _ in cues:
                if e <= lo or s >= hi:
                    continue
                pts = [r for r in rel if s <= r[1] < e]
                vlc = any(r[2] >= 0 for r in pts)
                app = [r for r in pts if r[4]]
                # clignotement : la replique s'est affichee puis a disparu avant sa fin (changement de fenetre)
                blink = bool(app) and any(not r[4] for r in pts[pts.index(app[0]):])
                rows.append({"debut_ms": s, "fin_ms": e, "vlc": vlc, "appli": bool(app), "clignote": blink,
                             "retard_ms": (app[0][1] - max(s, lo)) if app else None, "texte": txt[:40]})
            pret = next((r[0] for r in rel if r[5]), None)
            b = {"repliques": len(rows), "dessinees_par_vlc": sum(1 for r in rows if r["vlc"]),
                 "dessinees_par_appli": sum(1 for r in rows if r["appli"]),
                 "manquees": sum(1 for r in rows if not r["appli"] and not r["vlc"]),
                 "clignotent": sum(1 for r in rows if r["clignote"]),
                 "retard_max_ms": max((r["retard_ms"] for r in rows if r["retard_ms"] is not None), default=None),
                 "texte_appli_pret_s_apres_ouverture": pret,
                 "piste_vlc_active_releves": sum(1 for r in rel if r[2] >= 0), "releves": len(rel)}
            self.report["bilan_st"] = b
            self.report["repliques_st"] = rows
            self.log("bilan " + json.dumps(b, ensure_ascii=False))
            for r in rows:
                if r["vlc"] or not r["appli"]:
                    self.log(f"  replique {r['debut_ms']} ms : vlc={r['vlc']} appli={r['appli']}")
        self.step(bilan)

    def sc_espace(self):
        """Espace appuye en rafale (retour du 30/12 : delai, puis appuis ignores) : chaque appui bascule lecture et
        pause, sans attendre le disque. L'historique pointe vers 42 fichiers dont le test de presence prend 20 ms,
        comme sur un disque dur occupe. Video fabriquee a la volee, effacee a la fin."""
        import subprocess
        from . import library, paths
        p, h = self.player, self.host
        ecrit, vrai_ecrit = {"n": 0}, library._save_json
        dossier = tempfile.mkdtemp(prefix="lecteur-essai-espace-")
        self.temp_dirs.append(dossier)
        video = self.args.media[0] if self.args.media else os.path.join(dossier, "essai.mp4")
        lents = os.path.join(dossier, "lents")
        os.makedirs(lents)
        vrai = os.path.isfile
        lenteur = float(os.environ.get("LECTEUR_DISQUE_MS", "20")) / 1000       # 0 : appuis perdus seulement
        durees, calcul, etat = [], [], {"voulu": True, "perdus": 0, "appuis": 0}

        def fabrique():
            if not self.args.media:
                subprocess.run([paths.ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i",
                                "testsrc2=s=1920x1080:r=24:d=90", "-f", "lavfi", "-i", "sine=d=90", "-c:v", "libx264",
                                "-preset", "ultrafast", "-c:a", "aac", video], timeout=60, check=True,
                               creationflags=paths.CREATE_NO_WINDOW)
            for k in range(42):
                f = os.path.join(lents, f"video {k}.mkv")
                open(f, "w").close()
                self.ctx["library"].items.append({"path": f, "name": f"video {k}.mkv", "position": 200000,
                                                  "duration": 3000000, "last": 1000.0 - k, "thumb": ""})

            def lent(f):
                if lenteur and str(f).startswith(lents):
                    time.sleep(lenteur)
                return vrai(f)
            os.path.isfile = lent

            # chaque enregistrement (historique, reglages) prend 300 ms : le 31/12, une pause attendait la fin de
            # l'ecriture de la precedente (0,6 a 2,9 s, PC a 100 %)
            def ecrit_lent(f, d):
                if lenteur:
                    time.sleep(0.3)
                ecrit["n"] += 1
                return vrai_ecrit(f, d)
            library._save_json = ecrit_lent

        def volume(v):
            t = time.perf_counter()
            p.setVolume(v)
            durees.append(round((time.perf_counter() - t) * 1000, 1))

        def bilan_volume():
            self.verifie("volume regle 5 fois : rend la main en moins de 30 ms", max(durees) < 30, {"ms": durees[:]})
            durees.clear()

        def bilan_ecrit():
            """Rien de perdu : ce qui est sur le disque est la derniere valeur demandee."""
            with open(self.ctx["settings"].path, encoding="utf-8") as f:
                vol = json.load(f).get("volume")
            with open(self.ctx["library"].path, encoding="utf-8") as f:
                pos = next((i["position"] for i in json.load(f) if i["path"] == os.path.abspath(video)), None)
            voulu = self.ctx["library"]._find(video)["position"]
            self.verifie("reglages et position bien enregistres", vol == 0.35 and pos == voulu and ecrit["n"] > 0,
                         {"volume": vol, "position": pos, "voulue": voulu, "ecritures": ecrit["n"]})

        def appui():
            # l'etat avant l'appui doit etre celui voulu par l'appui precedent, sinon cet appui sera sans effet
            if p.playing != etat["voulu"]:
                etat["perdus"] += 1
                etat["voulu"] = p.playing
            t, c = time.perf_counter(), time.thread_time()
            h.key(Qt.Key.Key_Space, " ")
            durees.append(round((time.perf_counter() - t) * 1000, 1))
            calcul.append(round((time.thread_time() - c) * 1000, 1))     # le reste : tour attendu sur un PC charge
            etat["voulu"] = not etat["voulu"]
            etat["appuis"] += 1

        def vlc_joue():
            return str(p.mp.get_state()).split(".")[-1] == "Playing"

        def bilan(nom):
            self.verifie(f"{nom} : aucun appui perdu", etat["perdus"] == 0 and vlc_joue() == etat["voulu"] == p.playing,
                         {**etat, "vlc_joue": vlc_joue(), "etat": p.state})
            self.verifie(f"{nom} : l'appui rend la main en moins de 30 ms", max(durees) < 30,
                         {"ms": durees[:], "calcul_ms": calcul[:], "processeur": psutil.cpu_percent(None)})
            durees.clear()
            calcul.clear()
            etat.update(voulu=p.playing, perdus=0, appuis=0)

        self.step(fabrique, label="fabrique la video d'essai")
        self.step(lambda: self.call("openFile", video), wait=5000,
                  until=lambda: p.state == "playing" and p.bridge.frames_in > 3, label="ouvre la video")
        self.step(lambda: etat.update(voulu=p.playing))
        for ms in (30, 60, 90, 150, 300, 600):
            for _ in range(9):
                self.step(appui, wait=ms)
            self.step(None, wait=900)
            self.step(lambda ms=ms: bilan(f"rafale {ms} ms"))
        # VLC en retard : chaque ordre n'agit que 400 ms plus tard (fil de lecture bloque par le disque), et un ordre
        # conforme a l'etat encore affiche est ignore, comme dans lib/media_player.c
        vrai_mp = p.mp

        class Retard:
            def __getattr__(self, n):
                return getattr(vrai_mp, n)

            def set_pause(self, v):
                if vlc_joue() == bool(v):
                    QTimer.singleShot(400, lambda: vrai_mp.set_pause(v))
        self.step(lambda: setattr(p, "mp", Retard()), label="VLC en retard de 400 ms")
        for n in (2, 3, 4, 5):
            for _ in range(n):
                self.step(appui, wait=130)
            self.step(None, wait=2500)
            self.step(lambda n=n: bilan(f"VLC en retard, {n} appuis"))
        self.step(lambda: setattr(p, "mp", vrai_mp), wait=300)
        # pause longue puis reprise : la reprise ne doit pas passer pour une image figee (saut inutile)
        self.step(lambda: p.pause(), wait=3500)
        self.step(lambda: etat.update(filet=getattr(p, "_stall_fix_t", 0)))
        self.step(lambda: p.play(), wait=1000)
        self.step(lambda: self.verifie("reprise apres pause longue : pas de relance",
                                       getattr(p, "_stall_fix_t", 0) == etat["filet"] and vlc_joue(), {}))
        for v in (0.75, 0.65, 0.55, 0.45, 0.35):
            self.step(lambda v=v: volume(v), wait=60)
        self.step(bilan_volume)
        self.step(lambda: p.pause(), wait=2000)
        self.step(bilan_ecrit)
        self.step(lambda: setattr(library, "_save_json", vrai_ecrit))
        self.step(lambda: setattr(os.path, "isfile", vrai))

    def sc_miniatures(self):
        """Apercus de la frise (retour du 02/01) : ouvrir un fichier par-dessus un autre montrait les images du premier ;
        pendant le calcul, l'apercu defilait depuis le debut du film jusqu'a l'instant survole. Deux videos fabriquees :
        la couleur de l'image dit quel fichier et quel instant. Le calcul est ralenti comme sur un gros fichier.
        Avec --media : survol du vrai fichier pendant la lecture (delai de l'image, trous entre deux images)."""
        from PySide6.QtGui import QImage
        from . import jobs
        p, h, th = self.player, self.host, self.ctx["thumbs"]
        duree, vids, vus = 300, {}, []

        def source():
            s = self.item("apercu").property("source")
            return s.toLocalFile() if hasattr(s, "toLocalFile") else str(s)

        def survole(fr):
            h.mouse("move", *self.at("timeline", fr, 0.5))

        if self.args.media:
            self._miniatures_reel(source, survole)
            return
        dossier = tempfile.mkdtemp(prefix="lecteur-essai-miniatures-")
        self.temp_dirs.append(dossier)

        def fabrique():
            # fichier a : rouge ; fichier b : bleu ; le vert monte avec le temps (instant lisible dans l'image)
            for nom, r, b in (("a", 230, 20), ("b", 20, 230)):
                vids[nom] = os.path.join(dossier, nom + ".mp4")
                code, err = jobs.run(["-y", "-f", "lavfi", "-i", f"color=black:s=320x180:r=10:d={duree},format=gbrp,"
                                      f"geq=r={r}:b={b}:g='240*T/{duree}'", "-c:v", "libx264", "-preset", "ultrafast",
                                      "-g", "50", "-pix_fmt", "yuv420p", vids[nom]], timeout=100)
                if code:
                    self.report["errors"].append("video d'essai: " + err[-300:])

        def lit():
            """Image montree par la frise : (fichier, instant en s, nom), ou None si rien n'est montre."""
            src = source()
            if not src:
                return None
            c = QImage(src).pixelColor(150, 100)
            return "a" if c.red() > c.blue() else "b", round(c.green() / 240 * duree), os.path.basename(src)

        def guette(fr, s, nom, fichier):
            """Survole fr pendant s secondes : tout ce qui s'affiche doit etre l'instant demande du bon fichier."""
            t = {}

            def debut():
                vus.clear()
                t["t"] = time.perf_counter()
                survole(fr)

            def suit():
                x = lit()
                if not vus or vus[-1][1] != x:
                    vus.append((round((time.perf_counter() - t["t"]) * 1000), x))
                return time.perf_counter() - t["t"] > s

            def bilan():
                ims = [v for v in vus if v[1]]
                faux = [v for v in ims if v[1][0] != fichier or abs(v[1][1] - fr * duree) > 12]
                self.verifie(f"{nom} : rien d'autre que l'instant survole", not faux, {"nombre": len(faux), "faux": faux[:4]})
                self.verifie(f"{nom} : la bonne image vient vite", any(v not in faux and v[0] < 2500 for v in ims), vus[:6])
            self.step(debut, wait=0, until=suit, timeout=int(s * 1000) + 5000, label=nom)
            self.step(bilan)

        vrai_popen = jobs.popen

        def popen_lent(a, *r, **k):              # calcul de fond ralenti : 8 fois la vitesse de lecture
            i = a.index("-i")
            return vrai_popen([*a[:i], "-readrate", "8", *a[i:]], *r, **k)

        def ouvre(nom):
            self.step(lambda: self.call("openFile", vids[nom]), wait=0, label=f"ouvre {nom}",
                      until=lambda: p.state == "playing" and p.bridge.frames_in > 3 and p.duration > 0)
        self.step(fabrique, label="fabrique les videos d'essai")
        ouvre("a")
        self.step(None, wait=200, until=lambda: th.done, timeout=40000, label="apercus du fichier a complets")
        guette(0.5, 1.0, "fichier a complet", "a")
        self.step(lambda: self.capture("min-complet"))
        # b par-dessus a, souris restee sur la frise ; le calcul de b est lent
        self.step(lambda: setattr(jobs, "popen", popen_lent))
        ouvre("b")
        guette(0.8, 6.0, "b ouvert par-dessus a", "b")
        self.step(lambda: self.capture("min-par-dessus"))
        guette(0.55, 2.5, "b, autre endroit pendant le calcul", "b")
        for k in range(20):                      # balayage puis arret : l'image finale est celle de l'arret
            self.step(lambda k=k: survole(0.3 + 0.03 * k), wait=30)
        self.step(None, wait=400)
        guette(0.95, 2.0, "b, arret apres un balayage", "b")
        ouvre("a")                               # relu du cache
        guette(0.7, 1.5, "retour au fichier a", "a")
        # b avait ete quitte pendant son calcul : il doit reprendre et aller au bout
        self.step(lambda: setattr(jobs, "popen", vrai_popen))
        ouvre("b")
        self.step(None, wait=300, until=lambda: th.done, timeout=40000, label="apercus du fichier b complets")
        for fr in (0.02, 0.4, 0.99):
            guette(fr, 0.8, f"b complet, {round(fr * 100)} %", "b")

    def _miniatures_reel(self, source, survole):
        """Vrai fichier, cache vide : delai de l'image a 8 endroits juste apres l'ouverture, puis 10 s de balayage
        pendant la lecture, compare a 10 s sans toucher la frise (trous de plus de 100 ms entre deux images)."""
        import random
        p, hasard, delais, trous = self.player, random.Random(3), [], []
        mes = self.report["mesures_min"] = {}

        class Compteur(list):
            def append(self, x):
                trous.append(round(x[1] * 1000))
                super().append(x)
        self.open(self.args.media[0], "ouvre fichier")
        self.step(None, wait=0, until=lambda: p.duration > 0)
        for fr in (0.5, 0.9, 0.2, 0.7, 0.35, 0.97, 0.6, 0.1):
            t = {}

            def debut(fr=fr, t=t):
                survole(fr)
                t.update(t=time.perf_counter(), avant=source())

            def la(t=t):
                return source() not in ("", t["avant"])

            def fin(fr=fr, t=t):
                delais.append(round((time.perf_counter() - t["t"]) * 1000))
                self.capture(f"reel-{round(fr * 100)}")
            self.step(debut, wait=0, until=la, timeout=8000, label=f"survol a {round(fr * 100)} %")
            self.step(fin, wait=300)
        self.step(lambda: mes.update(delais_ms=delais), wait=0)
        for cle, bouge in (("sans_survol", False), ("balayage", True)):
            self.step(lambda: (trous.clear(), setattr(p.bridge, "gaps", Compteur())), wait=0, label=cle)
            for _ in range(100):
                self.step((lambda: survole(hasard.random())) if bouge else None, wait=100)
            self.step(lambda cle=cle: mes.__setitem__(cle, {"trous": len(trous), "pire_ms": max(trous, default=0)}))

    def sc_fluidite(self):
        """Fluidite pendant l'analyse : fichier --media lu 60 s a LECTEUR_SAUT_MS, mouchard des saccades branche
        (comme dans l'appli), images recues / vues / jetees et processeur. LECTEUR_INCRUSTES=0 : sans analyse."""
        from PySide6.QtCore import Signal
        from . import saccades
        p = self.player
        notes = self.report.setdefault("saccades", [])

        def note(*a, **k):
            line = " ".join(str(x) for x in a)
            notes.append(line)
            print(line, flush=True)
        saccades.print = note                     # le mouchard ecrit d'habitude dans le journal de l'appli

        class Vue(QObject):
            frameSwapped = Signal()
        vue = Vue()
        h = self.host
        h.timer.timeout.disconnect()

        def render():
            was = h.dirty
            h.render()
            if was:
                vue.frameSwapped.emit()
        h.timer.timeout.connect(render)
        saccades.install(self.app, vue, p)
        self._vue = vue
        self.open(self.args.media[0], "ouvre fichier")
        self.step(lambda: p.seek(int(os.environ.get("LECTEUR_SAUT_MS", "600000"))), wait=4000, label="saut")
        av = {}
        self.step(lambda: av.update(a=sum(r[1] - r[0] for r in p.incrust._seen)), wait=0)
        self.measure("lecture", 60)
        self.step(lambda: self.report.__setitem__("analyse_pendant_mesure_s", round(
            (sum(r[1] - r[0] for r in p.incrust._seen) - av["a"]) / 1000)))
        self.step(lambda: self.log(f"saccades {len(notes)} ; video analysee pendant la mesure "
                                   f"{self.report['analyse_pendant_mesure_s']} s ; passages {p.incrust.ffmpeg_runs}"))

    def sc_incrustations(self):
        """Sous-titres montes en haut quand du texte est incruste dans l'image la ou ils se poseraient (generique).
        Regles pures, puis la vraie appli sur deux videos fabriquees a la volee (16:9 et 2,39:1), effacees a la fin."""
        p = self.player
        dossier = tempfile.mkdtemp(prefix="lecteur-essai-incrustes-")
        self.temp_dirs.append(dossier)
        self.step(self._logique_incrustes, label="regles pures")
        vids = {}
        cartons = [(6, 9, 0.2, 0.78, 30, "réalisation"), (6, 9, 0.2, 0.83, 38, "JEAN DUPONT"),
                   (12.5, 15.5, 0.2, 0.78, 30, "musique originale"), (12.5, 15.5, 0.2, 0.83, 38, "CLAIRE MARTIN"),
                   (0, 75, 0.79, 0.865, 26, "CANAL ESSAI")]
        srt = [(2, 4, "Avant le générique"), (6.5, 8.5, "Pendant le premier carton"),
               (10, 12, "Entre les deux cartons"), (13, 15, "Pendant le second carton"),
               (30, 32, "Bien après le générique"), (40, 42, "{\\an8}Consigne du fichier : en haut")]
        cartons_b = [(4, 8, 0.25, 0.785, 34, "Paris, mai 1968"), (24, 28, 0.25, 0.89, 34, "Lyon, juin 1970")]
        srt_b = [(5, 7, "Bande noire, carton au-dessus"), (25, 27, "Carton tout en bas de l'image")]

        def fabrique():
            vids["a"] = self._video_essai(dossier, "essai-generique", 1280, 720, 75, cartons, srt)
            vids["b"] = self._video_essai(dossier, "essai-scope", 1280, 536, 45, cartons_b, srt_b)
            self.log(f"videos d'essai : {os.listdir(dossier)}")
        self.step(fabrique, label="fabrique les videos d'essai")
        self.step(lambda: self.call("openFile", vids["a"]), wait=0,
                  until=lambda: p.state == "playing" and p.bridge.frames_in > 3, label="ouvre la video 16:9")
        self.step(lambda: p.selectSubtitle("ext:0"), wait=100, label="sous-titres du fichier voisin")
        self.step(None, wait=200, until=lambda: p.incrust.covered(0, 74000), timeout=60000, label="analyse complete")
        self.step(lambda: self.verifie("analyse : intervalles trouves",
                                       len(p.incrust.intervals()) >= 2, p.incrust.intervals()))
        attendu = [False, True, True, True, False, True]
        noms = ["avant", "carton1", "entre", "carton2", "apres", "consigne"]
        for (a, b, _), haut, nom in zip(srt, attendu, noms):
            self._attend_replique(a, b)
            self.step(lambda nom=nom, haut=haut: self.verifie(f"16:9 replique {nom} {'en haut' if haut else 'en bas'}",
                                                               self._etat_st()["en_haut"] == haut, self._etat_st()))
            if nom in ("avant", "carton1"):
                self.step(lambda nom=nom: self.capture(f"incrust-{nom}"))
        # saut en arriere depuis une replique du generique : la replique d'avant redescend
        self._attend_replique(13, 15)
        self._attend_replique(2, 4)
        self.step(lambda: self.verifie("saut en arriere : replique hors generique en bas",
                                       not self._etat_st()["en_haut"], self._etat_st()))
        # lecture continue a travers la 2e replique : aucune variation de position pendant qu'elle est affichee
        ys = []
        self.step(lambda: p.seek(5800), wait=300, label="lecture de 5,8 s a 8,6 s")
        self.step(lambda: p.play(), wait=0)

        def echantillon():
            if p.time < 8600:
                e = self._etat_st()
                if e["texte"]:
                    ys.append(e["y"])
                return False
            return True
        self.step(None, wait=0, until=echantillon, timeout=10000)
        self.step(lambda: self.verifie("aucun saut pendant la replique", len(ys) > 10 and len(set(ys)) == 1,
                                       f"{len(ys)} releves, positions {sorted(set(ys))}"))
        cache = {}
        self.step(lambda: cache.update(n=p.incrust.ffmpeg_runs), wait=0)
        # fichier 2,39:1 : sous-titre dans la bande noire
        self.step(lambda: self.call("openFile", vids["b"]), wait=0,
                  until=lambda: p.state == "playing" and p.bridge.frames_in > 3, label="ouvre la video 2,39:1")
        self.step(lambda: p.selectSubtitle("ext:0"), wait=100)
        self.step(None, wait=200, until=lambda: p.incrust.covered(0, 44000), timeout=60000, label="analyse complete")
        for (a, b, _), haut, nom in zip(srt_b, [False, True], ["bande-noire", "tout-en-bas"]):
            self._attend_replique(a, b)
            self.step(lambda nom=nom, haut=haut: self.verifie(f"2,39:1 replique {nom} {'en haut' if haut else 'en bas'}"
                                                               " (carton repere)", self._etat_st()["zones"] and
                                                               self._etat_st()["en_haut"] == haut, self._etat_st()))
            self.step(lambda nom=nom: self.capture(f"incrust-scope-{nom}"))
        # second visionnage : resultat relu du cache, aucun ffmpeg
        self.step(lambda: self.call("openFile", vids["a"]), wait=0,
                  until=lambda: p.state == "playing" and p.bridge.frames_in > 3, label="rouvre la video 16:9")
        self.step(None, wait=1500, until=lambda: p.incrust.covered(0, 74000), timeout=10000, label="cache relu")
        self.step(lambda: self.verifie("second visionnage : rien n'est analyse", p.incrust.ffmpeg_runs == 0,
                                       f"passages ffmpeg {p.incrust.ffmpeg_runs}"))
        # changement de fichier pendant une analyse : ffmpeg arrete
        procs = {}

        def efface_cache_et_ouvre():
            from . import paths
            f = os.path.join(paths.media_cache(vids["a"]), "incrustes-v1.json")
            if os.path.isfile(f):
                os.remove(f)
            self.call("openFile", vids["a"])
        self.step(efface_cache_et_ouvre, wait=0, until=lambda: p.incrust.proc_alive(), timeout=10000,
                  label="analyse en cours sur la video 16:9 (cache efface)")
        # jusqu'a 10 s : ffmpeg est en priorite la plus basse, Windows met 2 a 5 s a le fermer sur un PC a 100 %
        # (mesure du 31/12, 7 ms sinon)
        self.step(lambda: procs.update(p=p.incrust._proc) or self.call("openFile", vids["b"]), wait=0,
                  label="changement de fichier")
        t0 = {}
        self.step(lambda: t0.update(t=time.perf_counter()), wait=0)
        self.step(None, wait=0, until=lambda: procs["p"] is None or procs["p"].poll() is not None
                  or time.perf_counter() - t0["t"] > 10, timeout=15000, label="fin de l'analyse precedente")
        self.step(lambda: self.verifie("changement de fichier : ffmpeg arrete",
                                       procs["p"] is not None and procs["p"].poll() is not None,
                                       {"analyse_deja_finie": procs["p"] is None,
                                        "tourne_encore": procs["p"] is not None and procs["p"].poll() is None}))
