"""Vignettes d'apercu de la timeline : ffmpeg ne decode que les images cles (-skip_frame nokey),
garde une image tous les N secondes, les ecrit en JPEG dans le cache. Une seule generation a la fois.
Ce calcul part du debut du film (100 s pour 5,8 Go sur disque dur, mesure du 02/01) : pendant ce temps, l'instant
survole est cherche a part, directement au bon endroit (0,2 s), comme thumbfast pour mpv. On ne montre jamais une image
prise loin de cet instant."""
import bisect
import json
import os
import re
import threading
import time

from PySide6.QtCore import QObject, Property, QUrl, Signal, Slot

from . import jobs, paths

THUMB_W = 384          # 196 px affiches, net jusqu'a 2x
INDEX = "index-v2.json"     # v2 : passage fin (une image par seconde) quand les images cles sont espacees
PRES_MS = 10000        # une image plus eloignee que ca de l'instant survole n'est pas montree
_SHOWINFO = re.compile(r"n:\s*(\d+)\s.*?pts_time:\s*([\d.]+)")
_PTS = re.compile(r"pts_time:\s*(-?[\d.]+)")
_ECHELLE = f"scale={THUMB_W}:-2:flags=fast_bilinear,showinfo"


class Thumbs(QObject):
    readyChanged = Signal()
    countChanged = Signal()

    def __init__(self):
        super().__init__()
        self._lock = threading.Lock()
        self._times = []
        self._files = []
        self._path = ""
        self._dur = 0              # ms ; 0 : pas encore connue
        self._lance = False        # calcul complet deja lance pour ce fichier
        self._ready = False
        self._proc = None
        self._gen = 0
        self._ponct = []           # images cherchees a la demande : (instant reel, demande, fichier)
        self._rates = []           # instants demandes sans resultat
        self._voulu = None         # dernier instant demande, pas encore cherche
        self._reveil = threading.Event()
        self.last_elapsed_s = 0.0
        self.done = False          # vrai quand les deux passages sont finis (ou cache relu)
        jobs.background(self._cherche)

    @Property(bool, notify=readyChanged)
    def ready(self):
        return self._ready

    @Property(int, notify=countChanged)
    def count(self):
        return len(self._times)

    @Property(str, notify=countChanged)
    def media(self):
        """Fichier dont les images sont montrees."""
        return self._path

    @Property(bool, notify=countChanged)
    def vide(self):
        """Aucune image a attendre (pas de fichier, ou rien a en tirer) : pas de cadre d'apercu."""
        return not self._path or bool(self._rates and not self._times and not self._ponct)

    def cancel(self):
        with self._lock:
            self._gen += 1
            self._voulu = None
            self.done = False
            p, self._proc = self._proc, None
        self._tue(p)

    @staticmethod
    def _tue(p):
        if p and p.poll() is None:
            try:
                p.kill()
            except Exception:
                pass

    def open(self, video_path):
        """Nouveau fichier : les images du precedent disparaissent tout de suite, celles deja en cache sont relues.
        Le calcul (start) vient plus tard, quand la lecture est installee."""
        self.cancel()
        with self._lock:
            gen = self._gen
            self._path, self._dur, self._lance = video_path, 0, False
            self._times, self._files, self._ponct, self._rates = [], [], [], []
            self._ready = False
        self.readyChanged.emit()
        self.countChanged.emit()
        if video_path:
            jobs.background(self._relit, video_path, gen)

    def _dossier(self, video_path):
        d = os.path.join(paths.media_cache(video_path), "apercu")
        os.makedirs(d, exist_ok=True)
        return d

    def _relit(self, video_path, gen):
        """Images d'une ouverture precedente. Vrai si elles sont completes."""
        try:
            cache = self._dossier(video_path)
            with open(os.path.join(cache, INDEX), encoding="utf-8") as f:
                data = json.load(f)
            times, files = [d[0] for d in data], [os.path.join(cache, d[1]) for d in data]
        except Exception:
            return False
        if not times:
            return False
        with self._lock:
            if gen != self._gen:
                return False
            self._times, self._files = times, files
            self._ready = self.done = True
        self.readyChanged.emit()
        self.countChanged.emit()
        return True

    def start(self, video_path, duration_ms):
        """Calcul complet, une fois par ouverture."""
        with self._lock:
            if video_path != self._path or self._lance or self._ready:
                return
            self._lance = True
            gen = self._gen
        jobs.background(self._work, video_path, max(1.0, (duration_ms or 0) / 1000.0), gen)

    def _pass(self, video_path, cache, interval, gen, prefix, keyframes):
        """Un passage ffmpeg : une image tous les `interval` s, publiee au fil de l'eau.
        Renvoie ([(ms, fichier)], vrai si ffmpeg est alle au bout)."""
        vf = f"select='isnan(prev_selected_t)+gte(t-prev_selected_t\\,{interval:.3f})'," + _ECHELLE
        args = ["-v", "info", "-y", "-threads", "1", "-filter_threads", "1"]
        if keyframes:
            args += ["-skip_frame", "nokey"]
        else:
            args += ["-skip_loop_filter", "all"]
        args += ["-i", video_path, "-an", "-sn", "-dn", "-vf", vf, "-fps_mode", "vfr", "-q:v", "6", "-atomic_writing", "1",
                 os.path.join(cache, prefix + "%05d.jpg")]
        p = jobs.popen(args)
        if p is None:
            return [], False
        with self._lock:
            actuel = gen == self._gen
            if actuel:
                self._proc = p
        entries, pending, code = [], [], -1
        try:
            for raw in iter(p.stderr.readline, b""):
                if gen != self._gen:
                    break
                line = raw.decode("utf-8", "replace")
                if "showinfo" not in line:
                    continue
                m = _SHOWINFO.search(line)
                if not m:
                    continue
                n, t = int(m.group(1)), float(m.group(2))
                entries.append((int(t * 1000), prefix + "%05d.jpg" % (n + 1)))
                pending.append(entries[-1])
                # l'encodeur JPEG garde quelques images en file : on ne publie qu'une image deja ecrite
                # (ecriture atomique : le fichier n'apparait qu'une fois complet)
                while pending and os.path.exists(os.path.join(cache, pending[0][1])):
                    self._publish(pending.pop(0), cache, gen)
            if gen != self._gen:
                self._tue(p)                 # fichier change entre le lancement et l'enregistrement de p
            code = p.wait(timeout=5)
        except Exception:
            pass
        for e in pending:
            if os.path.exists(os.path.join(cache, e[1])):
                self._publish(e, cache, gen)
        return [e for e in entries if os.path.exists(os.path.join(cache, e[1]))], code == 0

    def _work(self, video_path, dur, gen):
        t0 = time.perf_counter()
        if self._relit(video_path, gen):
            return
        cache = self._dossier(video_path)
        # 1) images cles seules : tres rapide
        entries, complet = self._pass(video_path, cache, max(1.0, min(10.0, dur / 300.0)), gen, "", True)
        with self._lock:
            if gen != self._gen:
                return
            self._ready = True
        self.readyChanged.emit()
        # 2) si les images cles sont espacees de plus de 2 s (cas courant : 5 a 10 s), passage fin qui decode
        #    tout, en arriere-plan basse priorite : une vignette toutes les 1 s (au plus 2000 par film)
        times = [e[0] for e in entries] + [int(dur * 1000)]
        gap = max((b - a for a, b in zip(times, times[1:])), default=0)
        if gap > 2000:
            fines, complet2 = self._pass(video_path, cache, max(1.0, dur / 2000.0), gen, "f", False)
            entries, complet = entries + fines, complet and complet2
        with self._lock:
            if gen != self._gen:
                return
            self._ponct = []                          # le calcul complet les remplace
        self.countChanged.emit()
        for f in os.listdir(cache):
            if f.startswith("d"):
                try:
                    os.remove(os.path.join(cache, f))
                except OSError:
                    pass
        if entries and complet:                       # interrompu : on ne garde pas un film a moitie couvert
            entries.sort()
            with open(os.path.join(cache, INDEX), "w", encoding="utf-8") as f:
                json.dump(entries, f)
        with self._lock:
            if gen == self._gen:
                self.last_elapsed_s = time.perf_counter() - t0
                self.done = True

    def _publish(self, entry, cache, gen):
        t, fn = entry
        with self._lock:
            if gen != self._gen:
                return
            i = bisect.bisect_left(self._times, t)
            if i < len(self._times) and self._times[i] == t:
                return
            self._times.insert(i, t)
            self._files.insert(i, os.path.join(cache, fn))
        self.countChanged.emit()

    # ------------------------------------------------------------------ instant survole
    def _proche(self, ms, pres=PRES_MS):
        """Image de l'instant ms, a moins de `pres` (verrou tenu) ; chaine vide si aucune."""
        best, f = pres, ""
        i = bisect.bisect_left(self._times, ms)
        for k in (i - 1, i):
            if 0 <= k < len(self._times) and abs(self._times[k] - ms) <= best:
                best, f = abs(self._times[k] - ms), self._files[k]
        for reel, demande, g in self._ponct:
            # image cle la plus proche de l'instant demande : elle vaut pour tout l'intervalle entre les deux
            lo, hi = min(reel, demande), max(reel, demande)
            if (not f or abs(reel - ms) < best) and max(lo - ms, ms - hi, 0) <= pres:
                best, f = abs(reel - ms), g
        return f

    @Slot(float, result=str)
    def sourceFor(self, ms):
        """URL de la vignette de l'instant ms ; chaine vide tant qu'aucune image proche n'est prete."""
        with self._lock:
            f = self._proche(ms)
            if not f and self._ready and any(abs(r - ms) <= PRES_MS for r in self._rates):
                f = self._proche(ms, float("inf"))     # rien a tirer de cet endroit du fichier : la plus proche
        return QUrl.fromLocalFile(f).toString() if f else ""

    @Slot(float)
    def demander(self, ms):
        """La frise est survolee a cet instant : si son image manque, on va la chercher. Ne touche pas au disque."""
        with self._lock:
            if not self._path or self._proche(ms) or any(abs(r - ms) <= PRES_MS for r in self._rates):
                self._voulu = None
                return
            self._voulu = ms
        self._reveil.set()

    def _cherche(self):
        """Fil des demandes : toujours la derniere, les precedentes sont oubliees (balayage de la frise)."""
        while True:
            self._reveil.wait()
            self._reveil.clear()
            with self._lock:
                ms, self._voulu = self._voulu, None
                gen, video = self._gen, self._path
            if ms is None:
                continue
            try:
                r = self._une_image(video, ms, gen)
            except Exception:
                r = None
            with self._lock:
                if gen != self._gen:
                    continue
                if r:
                    self._ponct.append(r)
                else:
                    self._rates.append(ms)
                encore = self._voulu is not None
            self.countChanged.emit()
            if encore:
                self._reveil.set()

    def _une_image(self, video, ms, gen):
        cache = self._dossier(video)
        # priorite haute : 0,3 s de calcul que la souris attend ; en priorite normale, 2 a 5 s sur un PC a 100 % (02/01)
        # fin du film : aucune image cle apres l'instant demande, on recule
        for recul in (0, 12000, 40000):
            t = max(0, ms - recul)
            f = os.path.join(cache, f"d{gen}-{int(t)}.jpg")
            code, err = jobs.run(["-v", "info", "-y", "-threads", "2", "-skip_frame", "nokey", "-noaccurate_seek", "-ss",
                                  f"{t / 1000:.3f}", "-i", video, "-an", "-sn", "-dn", "-vf", _ECHELLE, "-frames:v", "1",
                                  "-update", "1", "-q:v", "6", f], timeout=20, priority=jobs.ABOVE_NORMAL)
            m = _PTS.search(err)
            if code == 0 and m and os.path.isfile(f):
                return int(t + float(m.group(1)) * 1000), ms, f
            if t == 0 or gen != self._gen:
                return None
        return None
