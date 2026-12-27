"""Historique et positions de lecture, persistes en JSON dans %APPDATA%\\Lecteur."""
import json
import os
import time

from PySide6.QtCore import QObject, Property, QUrl, Signal, Slot

from . import jobs, paths

MAX_ITEMS = 200
RESUME_MIN_MS = 10_000          # en dessous : on recommence au debut
END_MARGIN_MS = 15_000          # a moins de 15 s de la fin (ou 97 %) : considere comme fini


def _nom(it):
    """Nom affiche : titre nettoye des mentions techniques s'il y en a, sinon le nom du fichier."""
    from .titres import titre
    base = it.get("name", os.path.basename(it["path"]))
    t = titre(it["path"])
    return t if t != os.path.splitext(base)[0] else base


def _save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


CREDITS_MS = 300_000            # arrete au generique : 90 % passes et moins de 5 min restantes (ref. Jellyfin 90 %)


def is_finished(pos, dur):
    return bool(dur) and (pos >= dur - END_MARGIN_MS or pos >= dur * 0.97
                          or (pos >= dur * 0.90 and dur - pos <= CREDITS_MS))


class Settings(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.path = os.path.join(paths.data_dir(), "reglages.json")
        self.data = {"volume": 0.8, "muted": False}
        self.data.update(_load_json(self.path, {}))

    def get(self, k, d=None):
        return self.data.get(k, d)

    def set(self, k, v):
        if self.data.get(k) != v:
            self.data[k] = v
            try:
                _save_json(self.path, self.data)
            except Exception:
                pass


class Library(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.path = os.path.join(paths.data_dir(), "historique.json")
        self.items = _load_json(self.path, [])
        if not isinstance(self.items, list):
            self.items = []
        # sans extension : un programme ouvert par erreur, pas une video (ffprobe propose en vitrine, 27/12)
        self.items = [it for it in self.items if os.path.splitext(it.get("path", ""))[1]]
        for it in self.items:                 # entrees arretees au generique avant la regle des 90 %
            if not it.get("finished") and is_finished(it.get("position", 0), it.get("duration", 0)):
                it["finished"], it["position"] = True, 0

    def _find(self, path):
        key = os.path.normcase(os.path.abspath(path))
        for it in self.items:
            if os.path.normcase(it.get("path", "")) == key:
                return it
        return None

    def save(self):
        try:
            _save_json(self.path, self.items[:MAX_ITEMS])
        except Exception:
            pass

    # ---- appele par le lecteur ----
    def opened(self, path, duration_ms=0):
        path = os.path.abspath(path)
        if not os.path.splitext(path)[1]:
            return
        it = self._find(path)
        if it is None:
            it = {"path": path, "position": 0, "duration": 0, "thumb": ""}
        else:
            self.items.remove(it)
        it["name"] = os.path.basename(path)
        it["folder"] = os.path.basename(os.path.dirname(path)) or os.path.dirname(path)
        if duration_ms:
            it["duration"] = int(duration_ms)
        it["last"] = time.time()
        self.items.insert(0, it)
        self.save()
        self.changed.emit()

    def resume_position(self, path):
        it = self._find(path)
        if not it:
            return 0
        pos, dur = it.get("position", 0), it.get("duration", 0)
        if pos < RESUME_MIN_MS or is_finished(pos, dur):
            return 0
        return int(pos)

    def update(self, path, position_ms, duration_ms, thumb=None, emit=True, trim=None):
        it = self._find(path)
        if not it:
            return
        if duration_ms:
            it["duration"] = int(duration_ms)
        fin = is_finished(position_ms, it.get("duration", 0))
        it["position"] = 0 if fin else int(position_ms)
        it["finished"] = fin
        if thumb is not None:
            it["thumb"] = thumb
            it["rev"] = int(time.time() * 1000)
            it["trim"] = list(trim) if trim else [0.0, 0.0]     # change l'adresse : l'image n'est pas reprise du cache
        self.save()
        if emit:
            self.changed.emit()

    def thumb_path(self, path):
        return os.path.join(paths.media_cache(path), "reprise.jpg")

    # ---- expose a QML ----
    def _visible(self):
        return [it for it in self.items if os.path.isfile(it.get("path", ""))]

    def _view(self, it):
        thumb = it.get("thumb", "")
        dur, pos = it.get("duration", 0), it.get("position", 0)
        return {
            "path": it["path"], "name": _nom(it), "folder": it.get("folder", ""),
            "duration": dur, "position": pos,
            "remaining": max(0, dur - pos) if dur else 0,
            "finished": bool(it.get("finished")),
            "progress": (pos / dur) if dur else 0.0,
            "trimTop": float((it.get("trim") or [0, 0])[0]),
            "trimBottom": float((it.get("trim") or [0, 0])[1]),
            "thumb": QUrl.fromLocalFile(thumb).toString() + "?" + str(int(it.get("rev", it.get("last", 0)))) if thumb and os.path.isfile(thumb) else "",
        }

    def _resume_item(self):
        # la DERNIERE video ouverte, si elle n'est pas finie (meme lancee 4 s puis fermee) : sinon « Reprendre »
        # ressortait un vieil episode entame au lieu de celui qu'on vient de commencer
        for it in self._visible():
            if not it.get("finished"):
                return it
            return None
        return None

    @Property("QVariant", notify=changed)
    def resumeItem(self):
        it = self._resume_item()
        return self._view(it) if it else None

    @Property("QVariantList", notify=changed)
    def recents(self):
        r = self._resume_item()
        return [self._view(it) for it in self._visible() if it is not r][:30]

    @Property(bool, notify=changed)
    def empty(self):
        return not self._visible()

    @Slot(str)
    def forget(self, path):
        it = self._find(path)
        if it:
            self.items.remove(it)
            self.save()
            self.changed.emit()

    def ensure_resume_thumb(self):
        """Si la vignette de reprise manque (appli coupee brutalement), la fabriquer avec ffmpeg."""
        it = self._resume_item()
        if not it:
            return
        thumb = it.get("thumb", "")
        if thumb and os.path.isfile(thumb):
            return
        path, pos = it["path"], it.get("position", 0)
        out = self.thumb_path(path)

        def work():
            code, _ = jobs.run(["-v", "error", "-y", "-ss", f"{pos / 1000:.3f}", "-i", path, "-frames:v", "1",
                                "-vf", "scale=640:-2", "-q:v", "3", out], timeout=60)
            if code == 0 and os.path.isfile(out):
                it["thumb"] = out
                self.save()
                self.changed.emit()
        jobs.background(work)
