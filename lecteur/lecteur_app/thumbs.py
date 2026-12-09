"""Vignettes d'apercu de la timeline : ffmpeg ne decode que les images cles (-skip_frame nokey),
garde une image tous les N secondes, les ecrit en JPEG dans le cache. Progressif : l'apercu
est utilisable pendant la generation. Une seule generation a la fois."""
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
_SHOWINFO = re.compile(r"n:\s*(\d+)\s.*?pts_time:\s*([\d.]+)")


class Thumbs(QObject):
    readyChanged = Signal()
    countChanged = Signal()

    def __init__(self):
        super().__init__()
        self._lock = threading.Lock()
        self._times = []
        self._files = []
        self._dir = ""
        self._ready = False
        self._proc = None
        self._gen = 0
        self.last_duration_s = 0.0
        self.last_elapsed_s = 0.0
        self.done = False          # vrai quand les deux passages sont finis (ou cache relu)

    @Property(bool, notify=readyChanged)
    def ready(self):
        return self._ready

    @Property(int, notify=countChanged)
    def count(self):
        return len(self._times)

    def cancel(self):
        self._gen += 1
        self.done = False
        p = self._proc
        self._proc = None
        if p and p.poll() is None:
            try:
                p.kill()
            except Exception:
                pass

    def start(self, video_path, duration_ms):
        self.cancel()
        gen = self._gen
        with self._lock:
            self._times, self._files = [], []
        self._ready = False
        self.readyChanged.emit()
        self.countChanged.emit()
        cache = os.path.join(paths.media_cache(video_path), "apercu")
        os.makedirs(cache, exist_ok=True)
        self._dir = cache
        idx = os.path.join(cache, INDEX)
        if os.path.isfile(idx):
            try:
                with open(idx, encoding="utf-8") as f:
                    data = json.load(f)
                with self._lock:
                    self._times = [d[0] for d in data]
                    self._files = [os.path.join(cache, d[1]) for d in data]
                self._ready = True
                self.done = True
                self.readyChanged.emit()
                self.countChanged.emit()
                return
            except Exception:
                pass
        dur = max(1.0, (duration_ms or 0) / 1000.0)
        jobs.background(self._work, video_path, cache, dur, gen)

    def _pass(self, video_path, cache, interval, gen, prefix, keyframes):
        """Un passage ffmpeg : une image tous les `interval` s, publiee au fil de l'eau. Renvoie [(ms, fichier)]."""
        vf = (f"select='isnan(prev_selected_t)+gte(t-prev_selected_t\\,{interval:.3f})',"
              f"scale={THUMB_W}:-2:flags=fast_bilinear,showinfo")
        args = ["-v", "info", "-y", "-threads", "1", "-filter_threads", "1"]
        if keyframes:
            args += ["-skip_frame", "nokey"]
        else:
            args += ["-skip_loop_filter", "all"]
        args += ["-i", video_path, "-an", "-sn", "-dn", "-vf", vf, "-fps_mode", "vfr", "-q:v", "6", "-atomic_writing", "1",
                 os.path.join(cache, prefix + "%05d.jpg")]
        p = jobs.popen(args)
        if p is None:
            return []
        self._proc = p
        entries, pending = [], []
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
                    self._publish(pending.pop(0), cache)
            p.wait(timeout=5)
        except Exception:
            pass
        if gen == self._gen:
            for e in pending:
                if os.path.exists(os.path.join(cache, e[1])):
                    self._publish(e, cache)
        return [e for e in entries if os.path.exists(os.path.join(cache, e[1]))]

    def _work(self, video_path, cache, dur, gen):
        t0 = time.perf_counter()
        # 1) images cles seules : tres rapide, l'apercu est utilisable tout de suite
        entries = self._pass(video_path, cache, max(1.0, min(10.0, dur / 300.0)), gen, "", True)
        if gen != self._gen:
            return
        self._ready = True
        self.readyChanged.emit()
        # 2) si les images cles sont espacees de plus de 2 s (cas courant : 5 a 10 s), passage fin qui decode
        #    tout, en arriere-plan basse priorite : une vignette toutes les 1 s (au plus 2000 par film)
        times = [e[0] for e in entries] + [int(dur * 1000)]
        gap = max((b - a for a, b in zip(times, times[1:])), default=0)
        if gap > 2000:
            entries += self._pass(video_path, cache, max(1.0, dur / 2000.0), gen, "f", False)
            if gen != self._gen:
                return
        if entries:
            entries.sort()
            with open(os.path.join(cache, INDEX), "w", encoding="utf-8") as f:
                json.dump(entries, f)
        self.last_elapsed_s = time.perf_counter() - t0
        self.done = True

    def _publish(self, entry, cache):
        t, fn = entry
        with self._lock:
            i = bisect.bisect_left(self._times, t)
            if i < len(self._times) and self._times[i] == t:
                return
            self._times.insert(i, t)
            self._files.insert(i, os.path.join(cache, fn))
        self.countChanged.emit()

    @Slot(float, result=str)
    def sourceFor(self, ms):
        """URL de la vignette la plus proche de l'instant ms (chaine vide si aucune)."""
        with self._lock:
            if not self._times:
                return ""
            i = bisect.bisect_left(self._times, ms)
            if i >= len(self._times):
                i = len(self._times) - 1
            elif i > 0 and ms - self._times[i - 1] < self._times[i] - ms:
                i -= 1
            return QUrl.fromLocalFile(self._files[i]).toString()
