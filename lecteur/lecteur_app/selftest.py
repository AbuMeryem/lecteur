"""Scenarios de test sans ecran : pilotent la vraie appli (souris, clavier simules), capturent les etats
et mesurent images recues / affichees + CPU. Lance par : Lecteur --selftest DOSSIER --scenario NOM."""
import json
import os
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
        getattr(self, "sc_" + args.scenario.replace("-", "_"))()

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
        self.measure("lecture", 12)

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
